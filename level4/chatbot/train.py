"""Entrypoint train: chạy baseline + các cấu hình MLP, chọn model, chọn ngưỡng, sinh báo cáo.

Quy trình (đúng quy tắc trong CLAUDE.md, tập test KHÔNG dùng để chọn gì cả):
1. Chia train/test 80/20 có stratify, theo nhóm câu có dấu / không dấu (dataset.py).
2. Mỗi ứng viên (baseline_<vectorizer>, mlp_<cấu hình>):
   - CV 5-fold trên train -> xác suất out-of-fold -> macro-F1 CV (dùng để chọn model);
   - fit trên toàn bộ train -> đo trên test (chỉ để báo cáo), vẽ confusion matrix;
   - MLP: fit thêm một lần trên 80% train, theo dõi loss trên 20% train còn lại -> loss curve.
3. Chọn model có macro-F1 CV cao nhất.
4. Chọn ngưỡng hỏi lại từ xác suất out-of-fold (train) + data/oos.txt.
5. Ghi models/ (baseline.joblib + baseline.json, mlp.*, best.json), reports/ (metrics.json, PNG) và MODEL_REPORT.md.

Chạy: docker compose run --rm train      (hoặc: docker compose run --rm dev python train.py)
"""
from __future__ import annotations

import os
import time
from dataclasses import asdict
from datetime import datetime

import numpy as np
from sklearn.metrics import accuracy_score, f1_score

import config
import evaluate as ev
from dataset import chia_theo_nhom, load_intents, load_oos, split_data, to_xy
from train_baseline import C, KINDS, build_pipeline, save_baseline
from train_mlp import CONFIGS, MLPClassifier

# Phần train dành ra làm validation khi vẽ loss curve (không đụng tới tập test)
VAL_SIZE = 0.2


def candidates() -> list[dict]:
    """Danh sách ứng viên: mỗi phần tử có name, type, params và make() trả model mới chưa fit."""
    ds = [
        {"name": f"baseline_{k}", "type": "baseline", "params": {"vectorizer": k, "C": C},
         "make": (lambda k=k: build_pipeline(k))}
        for k in KINDS
    ]
    ds += [
        {"name": c.name, "type": "mlp", "params": asdict(c), "make": (lambda c=c: MLPClassifier(c)), "cfg": c}
        for c in CONFIGS
    ]
    return ds


def loss_curve(cfg, x_train, y_train) -> dict:
    """Fit MLP trên 80% train, ghi loss train/validation mỗi epoch (validation = 20% train còn lại, chia theo nhóm câu)."""
    idx_tr, idx_va = chia_theo_nhom(x_train, y_train, VAL_SIZE, config.SEED)
    x_tr, y_tr = [x_train[i] for i in idx_tr], [y_train[i] for i in idx_tr]
    x_va, y_va = [x_train[i] for i in idx_va], [y_train[i] for i in idx_va]
    h = MLPClassifier(cfg).fit(x_tr, y_tr, x_va, y_va).history
    best_epoch = int(np.argmin(h["val_loss"])) + 1
    return {
        "history": h,
        "best_val_epoch": best_epoch,
        "min_val_loss": float(min(h["val_loss"])),
        "final_val_loss": float(h["val_loss"][-1]),
        "final_train_loss": float(h["train_loss"][-1]),
    }


def main() -> int:
    t_bat_dau = time.time()
    intents = load_intents()
    labels = [it["tag"] for it in intents]
    sp = split_data(*to_xy(intents))
    oos = load_oos()
    print(f"Train: {len(sp.x_train)} | Test: {len(sp.x_test)} | OOS: {len(oos)} | seed={config.SEED}")

    rows: dict[str, dict] = {}
    fitted: dict[str, object] = {}
    oofs: dict[str, np.ndarray] = {}
    curves: dict[str, dict] = {}
    for cand in candidates():
        name = cand["name"]
        t0 = time.time()
        oof = ev.cross_val_proba(cand["make"], sp.x_train, sp.y_train, labels, config.CV_FOLDS, config.SEED)
        y_oof = ev.proba_to_labels(oof, labels)
        model = cand["make"]().fit(sp.x_train, sp.y_train)
        m, y_pred = ev.score_model(model, sp.x_test, sp.y_test, labels, oos, config.THRESHOLD)
        m.update({
            "type": cand["type"],
            "params": cand["params"],
            "cv_macro_f1": float(f1_score(sp.y_train, y_oof, average="macro")),
            "cv_accuracy": float(accuracy_score(sp.y_train, y_oof)),
        })
        ev.save_confusion_matrix(
            sp.y_test, y_pred, labels, config.REPORTS_DIR / f"confusion_{name}.png", f"{name} – tập test"
        )
        if cand["type"] == "mlp":
            cv = loss_curve(cand["cfg"], sp.x_train, sp.y_train)
            ev.save_loss_curve(cv["history"], config.REPORTS_DIR / f"loss_{name}.png", f"Loss – {name}")
            curves[name] = cv
            m["loss"] = {k: v for k, v in cv.items() if k != "history"}
        m["train_seconds"] = round(time.time() - t0, 1)
        rows[name], fitted[name], oofs[name] = m, model, oof
        print(f"{name:<24} CV macro-F1={m['cv_macro_f1']:.3f} | test acc={m['accuracy']:.3f} "
              f"| test macro-F1={m['macro_f1']:.3f} | {m['train_seconds']}s")

    # ---- Chọn model theo CV trên train (hòa thì giữ ứng viên đứng trước, tức model đơn giản hơn) ----
    best = max(rows, key=lambda n: rows[n]["cv_macro_f1"])
    best_baseline = max((n for n in rows if rows[n]["type"] == "baseline"), key=lambda n: rows[n]["cv_macro_f1"])
    best_mlp = max((n for n in rows if rows[n]["type"] == "mlp"), key=lambda n: rows[n]["cv_macro_f1"])

    # ---- Chọn ngưỡng: xác suất out-of-fold của train + câu ngoài phạm vi ----
    oos_max = ev.proba_by_labels(fitted[best], oos, labels).max(axis=1)
    bang = ev.threshold_table(oofs[best], sp.y_train, labels, oos_max)
    threshold = ev.choose_threshold(bang)
    final, y_pred_best = ev.score_model(fitted[best], sp.x_test, sp.y_test, labels, oos, threshold)
    ev.save_confusion_matrix(
        sp.y_test, y_pred_best, labels, config.REPORTS_DIR / "confusion_best.png", f"Model chọn: {best} – tập test"
    )

    # ---- Lưu model ----
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    save_baseline(fitted[best_baseline], best_baseline)
    fitted[best_mlp].save(config.MODELS_DIR, prefix="mlp")
    best_info = {
        "name": best,
        "type": rows[best]["type"],
        "threshold": threshold,
        "cv_macro_f1": rows[best]["cv_macro_f1"],
        "test_accuracy": final["accuracy"],
        "test_macro_f1": final["macro_f1"],
        "baseline_name": best_baseline,
        "mlp_name": best_mlp,
        "labels": labels,
        "seed": config.SEED,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
    }
    ev.save_json(best_info, config.BEST_PATH)
    ev.save_json(
        {"best": best_info, "selected_by": f"cv_macro_f1 ({config.CV_FOLDS}-fold trên train)",
         "n_train": len(sp.x_train), "n_test": len(sp.x_test), "n_oos": len(oos),
         "models": rows, "threshold_table": bang, "best_at_threshold": final},
        config.REPORTS_DIR / "metrics.json",
    )
    write_model_report(rows, best, best_baseline, best_mlp, bang, threshold, final, len(sp.x_train),
                       len(sp.x_test), len(oos), labels)

    print(ev.format_report(f"Model chọn: {best}", final))
    print(f"Ngưỡng hỏi lại={threshold:.2f} | hỏi lại trên test={final['reject_rate_test']:.0%}, "
          f"trên oos={final['reject_rate_oos']:.0%}")
    print(f"Đã ghi {config.BEST_PATH.name}, reports/metrics.json, {config.MODEL_REPORT_PATH} "
          f"({time.time() - t_bat_dau:.0f}s)")
    return 0


# ---- MODEL_REPORT.md ----

def _anh(ten: str) -> str:
    """Đường dẫn ảnh trong reports/ tính từ vị trí của MODEL_REPORT.md."""
    rel = os.path.relpath(config.REPORTS_DIR / ten, config.MODEL_REPORT_PATH.parent)
    return rel.replace("\\", "/")


def _mo_ta(r: dict) -> str:
    p = r["params"]
    if r["type"] == "baseline":
        return f"TF-IDF `{p['vectorizer']}` + LogisticRegression (C={p['C']})"
    return (f"TF-IDF `{p['vectorizer']}` + MLP H={p['hidden']}, lr={p['lr']}, dropout={p['dropout']}, "
            f"{p['epochs']} epoch")


def write_model_report(rows, best, best_baseline, best_mlp, bang, threshold, final,
                       n_train, n_test, n_oos, labels) -> None:
    L: list[str] = []
    a = L.append
    a("# MODEL_REPORT – Chatbot nội bộ (phân loại intent)\n")
    a(f"Sinh tự động bởi `train.py` lúc {datetime.now():%Y-%m-%d %H:%M}. Seed = {config.SEED}.\n")
    a("## Dữ liệu và cách đánh giá\n")
    a(f"- {len(labels)} intent, {n_train + n_test} câu mẫu (đã bỏ trùng), chia **train {n_train} / test {n_test}** "
      f"(80/20, stratify, câu có dấu và không dấu cùng nội dung luôn chung một phía). {n_oos} câu ngoài phạm vi (`data/oos.txt`) không dùng để train.")
    a(f"- **Chọn model** bằng macro-F1 trên dự đoán out-of-fold của CV {config.CV_FOLDS}-fold **trong tập train**.")
    a("- **Chọn ngưỡng hỏi lại** bằng xác suất out-of-fold (train) và `oos.txt`.")
    a("- **Tập test chỉ dùng để báo cáo**, không dùng để chọn model, cấu hình hay ngưỡng.\n")

    a("## So sánh model và cấu hình\n")
    a("| Model | Cấu hình | CV macro-F1 (train) | Test accuracy | Test macro-F1 | Thời gian (s) |")
    a("|---|---|---:|---:|---:|---:|")
    for n, r in rows.items():
        ten = f"**{n}** ✅" if n == best else n
        a(f"| {ten} | {_mo_ta(r)} | {r['cv_macro_f1']:.3f} | {r['accuracy']:.3f} | {r['macro_f1']:.3f} "
          f"| {r['train_seconds']} |")
    a("")
    a(f"**Model được chọn: `{best}`** (macro-F1 CV cao nhất). Accuracy trên test: "
      f"**{final['accuracy']:.1%}** (mục tiêu ≥ 85%). Baseline tốt nhất: `{best_baseline}`; "
      f"MLP tốt nhất: `{best_mlp}`.\n")
    a(f"> Tập test chỉ có {n_test} câu, mỗi câu sai làm accuracy giảm {1 / n_test:.1%}. Vì vậy CV trên train "
      "là thước đo ổn định hơn để so sánh các model với nhau.\n")

    a("## Kết quả từng intent của model được chọn (tập test)\n")
    a("| Intent | Precision | Recall | F1 | Số câu |")
    a("|---|---:|---:|---:|---:|")
    for tag in labels:
        m = final["per_intent"][tag]
        a(f"| {tag} | {m['precision']:.2f} | {m['recall']:.2f} | {m['f1']:.2f} | {m['support']} |")
    a("")
    a("## Confusion matrix (tập test)\n")
    a(f"Model được chọn (`{best}`):\n\n![confusion best]({_anh('confusion_best.png')})\n")
    if best != best_baseline:
        a(f"Baseline tốt nhất (`{best_baseline}`) để so sánh:\n\n"
          f"![confusion baseline]({_anh(f'confusion_{best_baseline}.png')})\n")
    a("Confusion matrix của mọi ứng viên nằm trong `reports/confusion_<tên>.png`.\n")

    a("## Loss curve của MLP\n")
    a(f"Mỗi cấu hình được fit thêm một lần trên {1 - VAL_SIZE:.0%} tập train; loss validation đo trên "
      f"{VAL_SIZE:.0%} train còn lại (không phải tập test).\n")
    a("| Cấu hình | Epoch có val loss nhỏ nhất | Val loss nhỏ nhất | Val loss cuối | Train loss cuối | Nhận xét |")
    a("|---|---:|---:|---:|---:|---|")
    for n, r in rows.items():
        if r["type"] != "mlp":
            continue
        l = r["loss"]
        tang = l["final_val_loss"] / l["min_val_loss"] - 1
        nx = (f"val loss tăng lại {tang:.0%} sau epoch {l['best_val_epoch']}: bắt đầu overfit"
              if tang > 0.15 else "val loss ổn định, chưa thấy overfit rõ")
        a(f"| {n} | {l['best_val_epoch']} | {l['min_val_loss']:.3f} | {l['final_val_loss']:.3f} "
          f"| {l['final_train_loss']:.4f} | {nx} |")
    a("")
    for n, r in rows.items():
        if r["type"] == "mlp":
            a(f"![loss {n}]({_anh(f'loss_{n}.png')})")
    a("")

    a("## Ngưỡng hỏi lại\n")
    a("Nếu xác suất cao nhất < ngưỡng, bot trả lời \"Mình chưa hiểu, bạn nói rõ hơn được không?\" và ghi câu "
      "vào `logs/unknown.csv`. Điểm của một ngưỡng = trung bình của (tỷ lệ câu hợp lệ được trả lời đúng, "
      "tính trên dự đoán out-of-fold của train) và (tỷ lệ câu ngoài phạm vi bị hỏi lại). Chọn ngưỡng NHỎ NHẤT có điểm cách điểm cao nhất "
      "không quá 0.02, để bot ít hỏi lại câu hợp lệ.\n")
    a("| Ngưỡng | Câu hợp lệ trả lời đúng | Câu hợp lệ bị hỏi lại | Câu OOS bị hỏi lại | Điểm |")
    a("|---:|---:|---:|---:|---:|")
    for r in bang:
        dam = "**" if r["threshold"] == threshold else ""
        a(f"| {dam}{r['threshold']:.2f}{dam} | {r['valid_answered_correct']:.0%} | {r['valid_rejected']:.0%} "
          f"| {r['oos_rejected']:.0%} | {r['score']:.3f} |")
    a("")
    a(f"**Ngưỡng chọn: {threshold:.2f}** (ghi trong `models/best.json`, ghi đè được bằng biến môi trường "
      "`THRESHOLD`). Ở ngưỡng này, trên tập test: "
      f"{final['reject_rate_test']:.0%} câu hợp lệ bị hỏi lại; trên `oos.txt`: {final['reject_rate_oos']:.0%} "
      "câu ngoài phạm vi được hỏi lại.\n")
    a("> `oos.txt` vừa dùng để chọn ngưỡng vừa dùng để báo cáo tỷ lệ hỏi lại, nên con số trên OOS hơi lạc quan. "
      "Muốn đo khách quan cần thêm một bộ câu ngoài phạm vi riêng (xem `logs/unknown.csv` khi bot chạy thật).\n")

    path = config.MODEL_REPORT_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
