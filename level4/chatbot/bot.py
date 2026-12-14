"""IntentBot: dự đoán intent, trả lời theo mẫu, hỏi lại khi không chắc, nhớ ngữ cảnh câu trước.

- Đọc model theo models/best.json (do train.py ghi): baseline (joblib) hoặc MLP (state_dict).
- Xác suất cao nhất < ngưỡng -> trả lời CLARIFY và ghi một dòng vào logs/unknown.csv.
- Ngữ cảnh (`ctx`, mỗi phiên chat một dict): nhớ `last_intent`. Câu nối tiếp như "còn thứ Bảy thì sao?"
  được trả lời bằng `followups` của intent trước đó.

Thử nhanh trên terminal: docker compose run --rm dev python bot.py
"""
from __future__ import annotations

import csv
import json
import random
import re
from datetime import datetime
from pathlib import Path

import config
from dataset import load_intents
from preprocess import normalize_no_accents

CLARIFY = "Mình chưa hiểu, bạn nói rõ hơn được không?"
EMPTY = "Bạn muốn hỏi gì về nghỉ phép, lương, giờ làm, wifi, chấm công…? Cứ nhắn mình nhé."
# Dấu hiệu câu nối tiếp (so khớp trên chuỗi đã bỏ dấu: "còn" -> "con", "thì sao" -> "thi sao")
FOLLOWUP_MARKERS = ("con", "thi sao", "the con", "vay thi", "con ve", "neu")
# Câu ngắn (ít từ) cũng có thể là câu nối tiếp, ví dụ "thứ bảy?"
SHORT_WORDS = 4
UNKNOWN_HEADER = ["thoi_gian", "cau", "intent_du_doan", "prob"]


def load_classifier(models_dir: Path = config.MODELS_DIR) -> tuple[object, dict]:
    """Nạp model theo best.json. Trả về (model có predict_proba + classes_, nội dung best.json)."""
    models_dir = Path(models_dir)
    best_path = models_dir / "best.json"
    if not best_path.exists():
        raise FileNotFoundError(
            f"Chưa có {best_path}. Hãy train trước: docker compose run --rm train"
        )
    with open(best_path, encoding="utf-8") as f:
        best = json.load(f)
    if best["type"] == "mlp":
        from train_mlp import MLPClassifier  # import muộn: chỉ cần torch khi model là MLP

        return MLPClassifier.load(models_dir, prefix="mlp"), best
    import joblib

    return joblib.load(models_dir / "baseline.joblib"), best


def _co_tu(text_khong_dau: str, cum: str) -> bool:
    """`cum` xuất hiện trong câu như một cụm từ trọn vẹn (không khớp nửa từ)."""
    return re.search(rf"(?<!\w){re.escape(cum)}(?!\w)", text_khong_dau) is not None


class IntentBot:
    """Chatbot phân loại intent. Một bot dùng chung cho mọi phiên; ngữ cảnh mỗi phiên nằm trong `ctx`."""

    def __init__(
        self,
        classifier,
        intents: list[dict],
        threshold: float,
        log_path: Path | None = config.UNKNOWN_LOG,
        seed: int = config.SEED,
    ):
        self.classifier = classifier
        self.threshold = threshold
        self.log_path = Path(log_path) if log_path else None
        self.intents = {it["tag"]: it for it in intents}
        self._rng = random.Random(seed)
        # followups bỏ dấu sẵn để so khớp cả khi người dùng gõ không dấu
        self._followups = {
            tag: [(normalize_no_accents(k), v) for k, v in it.get("followups", {}).items()]
            for tag, it in self.intents.items()
        }

    @classmethod
    def from_models(cls, models_dir: Path = config.MODELS_DIR, threshold: float | None = None,
                    log_path: Path | None = config.UNKNOWN_LOG) -> "IntentBot":
        """Tạo bot từ model đã train. Ngưỡng: tham số > biến môi trường THRESHOLD > best.json."""
        clf, best = load_classifier(models_dir)
        if threshold is None:
            if config.THRESHOLD_OVERRIDE:
                threshold = float(config.THRESHOLD_OVERRIDE)
            else:
                threshold = float(best.get("threshold", config.DEFAULT_THRESHOLD))
        bot = cls(clf, load_intents(), threshold, log_path)
        bot.model_name = best["name"]
        return bot

    # ---- dự đoán ----
    def predict(self, text: str) -> tuple[str, float]:
        """Trả về (intent có xác suất cao nhất, xác suất đó)."""
        proba = self.classifier.predict_proba([text])[0]
        i = int(proba.argmax())
        return str(self.classifier.classes_[i]), float(proba[i])

    def _followup(self, tag: str | None, text_khong_dau: str) -> str | None:
        """Câu trả lời trong followups của `tag` nếu câu có chứa từ khóa tương ứng."""
        for khoa, tra_loi in self._followups.get(tag, []):
            if _co_tu(text_khong_dau, khoa):
                return tra_loi
        return None

    @staticmethod
    def _la_cau_noi_tiep(text_khong_dau: str) -> bool:
        return len(text_khong_dau.split()) <= SHORT_WORDS or any(
            _co_tu(text_khong_dau, m) for m in FOLLOWUP_MARKERS
        )

    # ---- trả lời ----
    def reply(self, text: str, ctx: dict | None = None) -> str:
        """Câu trả lời cho `text`. `ctx` (dict của phiên) được cập nhật `last_intent`."""
        ctx = {} if ctx is None else ctx
        if not text or not text.strip():
            return EMPTY
        khong_dau = normalize_no_accents(text)
        intent, prob = self.predict(text)
        truoc = ctx.get("last_intent")

        # 1. Câu nối tiếp chủ đề trước: "còn thứ Bảy thì sao?" sau khi hỏi giờ làm việc
        if truoc and (prob < self.threshold or self._la_cau_noi_tiep(khong_dau)):
            tl = self._followup(truoc, khong_dau)
            if tl:
                return tl

        # 2. Không chắc -> hỏi lại, ghi log để bổ sung dữ liệu sau
        if prob < self.threshold:
            self._log_unknown(text, intent, prob)
            return CLARIFY

        # 3. Chắc chắn -> câu trả lời cụ thể trong followups nếu có từ khóa, không thì câu mẫu
        ctx["last_intent"] = intent
        return self._followup(intent, khong_dau) or self._rng.choice(self.intents[intent]["responses"])

    def _log_unknown(self, text: str, intent: str, prob: float) -> None:
        """Ghi câu chưa hiểu vào CSV (tạo header nếu file mới)."""
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        moi = not self.log_path.exists() or self.log_path.stat().st_size == 0
        with open(self.log_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if moi:
                w.writerow(UNKNOWN_HEADER)
            w.writerow([datetime.now().isoformat(timespec="seconds"), text, intent, f"{prob:.4f}"])


if __name__ == "__main__":
    # Hội thoại thử trên terminal (không ghi log)
    bot = IntentBot.from_models(log_path=None)
    print(f"Model: {bot.model_name} | ngưỡng: {bot.threshold:.2f}")
    ctx: dict = {}
    for cau in ["xin chào", "giờ làm việc thế nào?", "còn thứ Bảy thì sao?", "wf cty pass la gi",
                "lam them ngay le tinh luong sao", "thời tiết hôm nay?", "cảm ơn nhé"]:
        intent, prob = bot.predict(cau)
        print(f"> {cau}\n  [{intent} {prob:.2f}] {bot.reply(cau, ctx)}")
