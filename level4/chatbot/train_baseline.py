"""Baseline: Pipeline(TfidfVectorizer, LogisticRegression), thử 4 kiểu vectorizer.

- word: tách từ bằng pyvi, n-gram từ (1, 2).
- char: n-gram ký tự (2, 5) trong từng từ (char_wb), chịu được sai chính tả.
- char_noaccent: như char nhưng bỏ dấu trước, câu có dấu và không dấu dùng chung đặc trưng.
- char_word_noaccent: ghép char_noaccent với n-gram từ (1, 2) không dấu. Ký tự chịu được sai chính tả,
  còn từ / cặp từ nguyên vẹn ("o dau", "phong van") giúp tách các chủ đề chung nhiều cụm ký tự.

Cả pipeline (gồm vectorizer) chỉ fit trên tập train, nên vectorizer không "thấy" từ vựng của test.
Kiểu vectorizer được lưu chọn bằng cross-validation trên train (macro-F1); tập test chỉ để báo cáo.
train.py dùng lại `build_vectorizer` / `build_pipeline` để so sánh baseline với MLP.

Chạy riêng baseline: docker compose run --rm dev python train_baseline.py
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import FeatureUnion, Pipeline

import config
import evaluate as ev
from dataset import load_intents, load_oos, split_data, to_xy
from preprocess import normalize, normalize_no_accents, preprocess

KINDS = ("word", "char", "char_noaccent", "char_word_noaccent")
# C cố định từ trước (không dò trên test). C lớn hơn mặc định vì dữ liệu ít, TF-IDF thưa:
# C=1 cho xác suất quá "phẳng", câu đúng cũng khó vượt ngưỡng hỏi lại.
C = 10.0


def build_vectorizer(kind: str) -> TfidfVectorizer | FeatureUnion:
    """TF-IDF chưa fit cho kiểu `kind` (một trong `KINDS`)."""
    if kind == "word":
        # preprocess đã tách từ (từ ghép nối bằng "_"), nên chỉ cần tách theo khoảng trắng
        return TfidfVectorizer(
            preprocessor=preprocess, token_pattern=r"\S+", ngram_range=(1, 2), sublinear_tf=True
        )
    if kind == "char":
        return TfidfVectorizer(
            preprocessor=normalize, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True
        )
    if kind == "char_noaccent":
        # Bỏ dấu trước khi cắt n-gram: "giờ làm" và "gio lam" cho cùng đặc trưng
        return TfidfVectorizer(
            preprocessor=normalize_no_accents, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True
        )
    if kind == "char_word_noaccent":
        # Ghép hai bộ đặc trưng không dấu: n-gram ký tự và từ / cặp từ (tách theo khoảng trắng)
        tu = TfidfVectorizer(
            preprocessor=normalize_no_accents, token_pattern=r"\S+", ngram_range=(1, 2), sublinear_tf=True
        )
        return FeatureUnion([("ky_tu", build_vectorizer("char_noaccent")), ("tu", tu)])
    raise ValueError(f"Kiểu vectorizer không hợp lệ: {kind!r} (chọn một trong {KINDS})")


def build_pipeline(kind: str) -> Pipeline:
    """Pipeline chưa fit: TF-IDF kiểu `kind` + LogisticRegression."""
    clf = LogisticRegression(C=C, max_iter=2000, random_state=config.SEED)
    return Pipeline([("tfidf", build_vectorizer(kind)), ("clf", clf)])



def save_baseline(pipe: Pipeline, name: str, models_dir: Path = config.MODELS_DIR) -> None:
    """Lưu baseline.joblib kèm baseline.json ghi tên model, để bot.py đối chiếu với best.json khi nạp."""
    models_dir = Path(models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, models_dir / "baseline.joblib")
    with open(models_dir / "baseline.json", "w", encoding="utf-8") as f:
        json.dump({"name": name}, f, ensure_ascii=False)


def main() -> int:
    intents = load_intents()
    labels = [it["tag"] for it in intents]
    sp = split_data(*to_xy(intents))
    oos = load_oos()
    print(f"Train: {len(sp.x_train)} câu | Test: {len(sp.x_test)} câu | OOS: {len(oos)} câu")

    ket_qua: dict[str, dict] = {}
    pipelines: dict[str, Pipeline] = {}
    for kind in KINDS:
        oof = ev.cross_val_proba(
            lambda: build_pipeline(kind), sp.x_train, sp.y_train, labels, config.CV_FOLDS, config.SEED
        )
        cv_f1 = float(f1_score(sp.y_train, ev.proba_to_labels(oof, labels), average="macro"))
        pipe = build_pipeline(kind).fit(sp.x_train, sp.y_train)
        m, y_pred = ev.score_model(pipe, sp.x_test, sp.y_test, labels, oos, config.THRESHOLD)
        m["cv_macro_f1"] = cv_f1
        m["n_features"] = len(pipe.named_steps["tfidf"].get_feature_names_out())
        ev.save_confusion_matrix(
            sp.y_test, y_pred, labels,
            config.REPORTS_DIR / f"confusion_baseline_{kind}.png",
            f"Baseline TF-IDF ({kind}) + LogisticRegression – tập test",
        )
        ket_qua[kind] = m
        pipelines[kind] = pipe
        print(ev.format_report(f"baseline_{kind}", m))
        print(
            f"    CV macro-F1 (train)={cv_f1:.3f} | số đặc trưng={m['n_features']} | "
            f"hỏi lại @{config.THRESHOLD}: test={m['reject_rate_test']:.0%}, oos={m['reject_rate_oos']:.0%}"
        )

    # Chọn theo CV trên train, không theo điểm test
    chon = max(KINDS, key=lambda k: ket_qua[k]["cv_macro_f1"])
    save_baseline(pipelines[chon], f"baseline_{chon}")
    ev.save_json(
        {"selected": chon, "selected_by": f"cv_macro_f1 ({config.CV_FOLDS}-fold trên train)",
         "seed": config.SEED, "C": C, "results": ket_qua},
        config.REPORTS_DIR / "metrics_baseline.json",
    )
    print(f"Chọn '{chon}' (CV macro-F1 cao nhất) -> models/baseline.joblib, reports/metrics_baseline.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
