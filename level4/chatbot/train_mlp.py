"""MLP 2 lớp bằng PyTorch trên vector TF-IDF, vòng lặp train tự viết.

Kiến trúc: Linear(V, H) -> ReLU -> Dropout(p) -> Linear(H, số intent).
Loss: CrossEntropyLoss (đã gồm softmax + log), optimizer Adam.
Mỗi epoch: forward -> loss -> zero_grad -> backward -> step; ghi loss train (và validation nếu có).

`MLPClassifier` có `fit`, `predict_proba`, `predict`, `classes_` giống scikit-learn,
nên dùng chung được `evaluate.cross_val_proba` và `evaluate.score_model` với baseline.

Chạy riêng (thử các cấu hình, in kết quả): docker compose run --rm dev python train_mlp.py
"""
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

import joblib
import numpy as np
import torch
from torch import nn

import config
from train_baseline import build_vectorizer


@dataclass(frozen=True)
class MLPConfig:
    """Một cấu hình MLP. `epochs` cố định từ trước, không dừng sớm theo tập test."""

    name: str
    hidden: int = 128
    lr: float = 1e-3
    dropout: float = 0.5
    epochs: int = 120
    batch_size: int = 32
    weight_decay: float = 1e-4
    vectorizer: str = "char_noaccent"  # kiểu tốt nhất theo CV của baseline (xem train_baseline.py)


# Các cấu hình được thử (đề bài: ít nhất 3). Chọn cấu hình bằng CV trên train trong train.py.
CONFIGS = [
    MLPConfig("mlp_h64_lr1e-3_d0.2", hidden=64, lr=1e-3, dropout=0.2),
    MLPConfig("mlp_h128_lr5e-3_d0.5", hidden=128, lr=5e-3, dropout=0.5),
    MLPConfig("mlp_h256_lr1e-3_d0.5", hidden=256, lr=1e-3, dropout=0.5),
    MLPConfig("mlp_h256_lr5e-3_d0.2", hidden=256, lr=5e-3, dropout=0.2),
    # Cùng kiến trúc với cấu hình thứ 3, thêm đặc trưng từ / cặp từ không dấu (xem train_baseline.py)
    MLPConfig("mlp_cw_h256_lr1e-3_d0.5", hidden=256, lr=1e-3, dropout=0.5, vectorizer="char_word_noaccent"),
]


def set_seed(seed: int) -> None:
    """Cố định seed cho random, numpy và torch để kết quả lặp lại được."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


class MLP(nn.Module):
    """Mạng 2 lớp: Linear -> ReLU -> Dropout -> Linear (đầu ra là logit, chưa softmax)."""

    def __init__(self, n_in: int, hidden: int, n_out: int, dropout: float):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_in, hidden),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, n_out),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class MLPClassifier:
    """Gói TF-IDF (fit trên train) + MLP thành một model phân loại intent."""

    def __init__(self, cfg: MLPConfig, seed: int = config.SEED):
        self.cfg = cfg
        self.seed = seed
        self.vectorizer = None
        self.model: MLP | None = None
        self.classes_: list[str] = []
        self.history: dict[str, list[float]] = {"train_loss": [], "val_loss": []}

    # ---- train ----
    def fit(self, x: list[str], y: list[str], x_val=None, y_val=None) -> "MLPClassifier":
        """Train trên (x, y). Nếu có (x_val, y_val) thì ghi thêm loss validation mỗi epoch để vẽ."""
        set_seed(self.seed)
        cfg = self.cfg
        self.vectorizer = build_vectorizer(cfg.vectorizer).fit(x)  # chỉ fit trên dữ liệu train
        self.classes_ = sorted(set(y))
        X, Y = self._to_tensor(x), self._to_index(y)
        self.model = MLP(X.shape[1], cfg.hidden, len(self.classes_), cfg.dropout)
        opt = torch.optim.Adam(self.model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
        loss_fn = nn.CrossEntropyLoss()
        gen = torch.Generator().manual_seed(self.seed)  # thứ tự batch cố định theo seed

        co_val = x_val is not None and len(x_val) > 0
        if co_val:
            Xv, Yv = self._to_tensor(x_val), self._to_index(y_val)
        self.history = {"train_loss": [], "val_loss": []}
        n = len(Y)
        for _ in range(cfg.epochs):
            self.model.train()
            tong = 0.0
            for idx in torch.randperm(n, generator=gen).split(cfg.batch_size):
                opt.zero_grad()
                loss = loss_fn(self.model(X[idx]), Y[idx])
                loss.backward()
                opt.step()
                tong += loss.item() * len(idx)
            self.history["train_loss"].append(tong / n)
            if co_val:
                self.model.eval()
                with torch.no_grad():
                    self.history["val_loss"].append(loss_fn(self.model(Xv), Yv).item())
        self.model.eval()
        return self

    # ---- dự đoán ----
    def predict_proba(self, x: list[str]) -> np.ndarray:
        """Xác suất từng intent (softmax của logit), cột theo `classes_`."""
        self.model.eval()
        with torch.no_grad():
            return torch.softmax(self.model(self._to_tensor(x)), dim=1).numpy()

    def predict(self, x: list[str]) -> list[str]:
        return [self.classes_[i] for i in self.predict_proba(x).argmax(axis=1)]

    # ---- lưu / nạp ----
    def save(self, models_dir: Path = config.MODELS_DIR, prefix: str = "mlp") -> None:
        """Lưu state_dict (mlp.pt), cấu hình + nhãn (mlp.json) và vectorizer (mlp_vectorizer.joblib)."""
        models_dir = Path(models_dir)
        models_dir.mkdir(parents=True, exist_ok=True)
        torch.save(self.model.state_dict(), models_dir / f"{prefix}.pt")
        joblib.dump(self.vectorizer, models_dir / f"{prefix}_vectorizer.joblib")
        meta = {
            "config": asdict(self.cfg),
            "classes": self.classes_,
            "n_features": len(self.vectorizer.get_feature_names_out()),
            "seed": self.seed,
        }
        with open(models_dir / f"{prefix}.json", "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, models_dir: Path = config.MODELS_DIR, prefix: str = "mlp") -> "MLPClassifier":
        models_dir = Path(models_dir)
        with open(models_dir / f"{prefix}.json", encoding="utf-8") as f:
            meta = json.load(f)
        obj = cls(MLPConfig(**meta["config"]), seed=meta["seed"])
        obj.classes_ = meta["classes"]
        obj.vectorizer = joblib.load(models_dir / f"{prefix}_vectorizer.joblib")
        obj.model = MLP(meta["n_features"], obj.cfg.hidden, len(obj.classes_), obj.cfg.dropout)
        obj.model.load_state_dict(torch.load(models_dir / f"{prefix}.pt", map_location="cpu"))
        obj.model.eval()
        return obj

    # ---- tiện ích ----
    def _to_tensor(self, x: list[str]) -> torch.Tensor:
        """Câu -> vector TF-IDF dạng dense (dữ liệu nhỏ nên dense vẫn nhẹ)."""
        return torch.tensor(self.vectorizer.transform(list(x)).toarray(), dtype=torch.float32)

    def _to_index(self, y: list[str]) -> torch.Tensor:
        vi_tri = {c: i for i, c in enumerate(self.classes_)}
        return torch.tensor([vi_tri[t] for t in y], dtype=torch.long)


if __name__ == "__main__":
    # Chạy nhanh để xem từng cấu hình; train.py mới là entrypoint đầy đủ (CV, chọn model, báo cáo).
    # Chỉ in CV macro-F1 trên train, không in điểm test, để không ai chọn cấu hình theo tập test.
    from dataset import load_intents, split_data, to_xy
    from evaluate import cross_val_proba, proba_to_labels
    from sklearn.metrics import f1_score

    sp = split_data(*to_xy(load_intents()))
    labels = sorted(set(sp.y_train))
    for c in CONFIGS:
        oof = cross_val_proba(lambda c=c: MLPClassifier(c), sp.x_train, sp.y_train, labels,
                              config.CV_FOLDS, config.SEED)
        f1 = f1_score(sp.y_train, proba_to_labels(oof, labels), average="macro")
        print(f"{c.name:<24} CV macro-F1 ({config.CV_FOLDS}-fold trên train)={f1:.3f}")
