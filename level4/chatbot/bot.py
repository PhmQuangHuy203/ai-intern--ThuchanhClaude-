"""IntentBot: dự đoán intent, trả lời theo mẫu, hỏi lại khi không chắc, nhớ ngữ cảnh câu trước.

- Đọc model theo models/best.json (do train.py ghi): baseline (joblib) hoặc MLP (state_dict).
- Xác suất cao nhất < ngưỡng -> hỏi lại và ghi một dòng vào logs/unknown.csv. Có chủ đề đủ khả năng
  (xác suất >= GOI_Y_MIN) thì hỏi lại kèm tối đa 2 gợi ý ("Bạn muốn hỏi về 1. lương thưởng hay
  2. làm thêm giờ?"), lưu ở ctx["goi_y"]; câu kế tiếp "1" / "2" / tên chủ đề được trả lời theo câu gốc.
  Không có thì trả lời CLARIFY.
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
# Giờ Việt Nam và tên thứ: khai báo ở config (dùng chung với cham_cong.py)
GIO_VN = config.GIO_VN
THU = config.THU
# Độ giống cosine tối thiểu (0–1) giữa câu hỏi và một cặp hỏi–đáp đã dạy để dùng câu trả lời đã dạy.
# So bằng TF-IDF từ + cặp từ trên chuỗi bỏ dấu; IDF tính trên mọi câu mẫu nên từ chung chung
# ("toi", "muon", "la gi") ít trọng số. Đo trên dữ liệu 2026-12-16: câu cùng ý 0.54–0.83,
# câu của chủ đề khác và câu ngoài phạm vi (oos.txt) tối đa 0.35 -> chọn 0.45, khoảng giữa hai mức.
QA_SIM = 0.45

# ---- Hỏi lại có gợi ý ----
# Khi không chắc (xác suất cao nhất < ngưỡng), bot gợi ý tối đa 2 chủ đề có xác suất >= GOI_Y_MIN thay vì
# chỉ nói "chưa hiểu". Đo ngày 2026-12-19 trên xác suất out-of-fold của train (không dùng test) + oos.txt,
# ngưỡng 0.70: trong 103 câu hợp lệ bị hỏi lại, gợi ý chứa đúng chủ đề ở 57 câu khi GOI_Y_MIN=0.10,
# 54 câu khi 0.25, 50 câu khi 0.30; còn số câu ngoài phạm vi bị gợi ý giảm 43/47 -> 22/47 -> 18/47.
# Chọn 0.25: mất ít gợi ý đúng mà bớt được một nửa gợi ý vô nghĩa cho câu ngoài phạm vi.
GOI_Y_MIN = 0.25
SO_GOI_Y = 2
# Chủ đề không đem ra gợi ý: hỏi "bạn muốn chào hỏi hay tạm biệt?" thì vô nghĩa.
# Intent có "chi_theo_tu_khoa" cũng không được gợi ý (xem IntentBot._goi_y).
KHONG_GOI_Y = {"chao_hoi", "tam_biet", "hoi_tham", "phan_nan"}
# Tên dễ đọc của từng chủ đề (dùng trong câu gợi ý và giao diện); tag chưa có ở đây thì hiện tag bỏ "_"
TEN_CHU_DE = {
    "nghi_phep": "nghỉ phép", "luong_thuong": "lương thưởng", "gio_lam_viec": "giờ làm việc", "wifi": "wifi",
    "cham_cong": "chấm công", "bao_hiem": "bảo hiểm", "dong_phuc": "đồng phục", "phong_hop": "phòng họp",
    "tang_ca": "làm thêm giờ", "lien_he_hr": "liên hệ Nhân sự", "tuyen_dung": "tuyển dụng", "gui_xe": "gửi xe",
    "dia_chi": "địa chỉ công ty", "gioi_thieu": "giới thiệu công ty", "ho_tro_it": "hỗ trợ IT (máy tính, máy in, email)",
    "chao_hoi": "chào hỏi", "tam_biet": "tạm biệt", "hoi_tham": "hỏi thăm (thời tiết, ngày giờ, sức khỏe)",
    "phan_nan": "góp ý cho bot",
}
# Người dùng chọn gợi ý bằng số: "1", "số 2", "cái 1", "chủ đề 2" (so trên chuỗi bỏ dấu)
_CHON_SO = re.compile(r"^(?:so|cai|chu de|y)?\s*(\d)$")
# Đồng ý khi chỉ có 1 gợi ý: "đúng", "phải", "ừ", "có", "ok"
_DONG_Y = {"dung", "dung roi", "phai", "u", "uh", "co", "ok", "oke", "dung vay", "chuan"}


def ten_chu_de(tag: str) -> str:
    return TEN_CHU_DE.get(tag, tag.replace("_", " "))


def cau_goi_y(tags: list[str]) -> str:
    """Câu hỏi lại kèm chủ đề gợi ý (đánh số để người dùng gõ 1 / 2 thay cho bấm nút)."""
    if len(tags) == 1:
        return (f"Mình chưa chắc ý bạn. Có phải bạn hỏi về **{ten_chu_de(tags[0])}** không? "
                "Bấm nút bên dưới hoặc gõ 1 để chọn; nếu không phải, bạn hỏi lại cụ thể hơn nhé.")
    ds = " hay ".join(f"**{i}. {ten_chu_de(t)}**" for i, t in enumerate(tags, 1))
    so = " / ".join(str(i) for i in range(1, len(tags) + 1))
    return (f"Mình chưa chắc ý bạn. Bạn muốn hỏi về {ds}? "
            f"Bấm nút bên dưới hoặc gõ {so}; nếu không phải, bạn hỏi lại cụ thể hơn nhé.")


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

        clf = MLPClassifier.load(models_dir, prefix="mlp")
        _kiem_tra_ten(best["name"], clf.cfg.name, models_dir / "mlp.json")
        return clf, best
    import joblib

    ten_file = models_dir / "baseline.json"  # train.py / train_baseline.py ghi kèm baseline.joblib
    if ten_file.exists():
        with open(ten_file, encoding="utf-8") as f:
            _kiem_tra_ten(best["name"], json.load(f).get("name"), ten_file)
    return joblib.load(models_dir / "baseline.joblib"), best


def _kiem_tra_ten(ten_best: str, ten_file: str | None, nguon: Path) -> None:
    """Báo lỗi nếu file model không phải model mà best.json chọn (ví dụ bị train_baseline.py ghi đè)."""
    if ten_file != ten_best:
        raise ValueError(
            f"best.json chọn '{ten_best}' nhưng {nguon.name} là '{ten_file}'. "
            "Hãy train lại đầy đủ: docker compose run --rm train"
        )


def dien_thoi_gian(cau: str, luc: datetime | None = None) -> str:
    """Thay {gio}, {thu}, {ngay} trong câu trả lời bằng thời điểm hiện tại (giờ Việt Nam).

    Dùng str.replace thay cho str.format để câu trả lời có dấu ngoặc nhọn khác không bị lỗi.
    """
    if "{" not in cau:
        return cau
    luc = luc or datetime.now(GIO_VN)
    return (cau.replace("{gio}", luc.strftime("%H:%M"))
               .replace("{thu}", THU[luc.weekday()])
               .replace("{ngay}", luc.strftime("%d/%m/%Y")))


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
        # Cặp hỏi–đáp được dạy qua giao diện (mục "qa" của intent): (tag, câu bỏ dấu, câu trả lời)
        self._qa = [(tag, q["tra_loi"]) for tag, it in self.intents.items() for q in it.get("qa", [])]
        self._qa_vec, self._qa_mat = None, None
        if self._qa:
            from sklearn.feature_extraction.text import TfidfVectorizer

            cau_qa = [normalize_no_accents(q["cau"]) for it in self.intents.values() for q in it.get("qa", [])]
            tat_ca = [normalize_no_accents(p) for it in self.intents.values() for p in it["patterns"]] + cau_qa
            self._qa_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(tat_ca)
            self._qa_mat = self._qa_vec.transform(cau_qa)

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

    def voi_du_lieu(self, intents: list[dict]) -> "IntentBot":
        """Bot mới dùng lại model đang chạy với dữ liệu trả lời mới (không đọc lại models/, an toàn khi đang train)."""
        bot = IntentBot(self.classifier, intents, self.threshold, self.log_path)
        bot.model_name = getattr(self, "model_name", "")
        return bot

    # ---- dự đoán ----
    def predict(self, text: str) -> tuple[str, float]:
        """Trả về (intent có xác suất cao nhất, xác suất đó)."""
        return self.xep_hang(text)[0]

    def xep_hang(self, text: str) -> list[tuple[str, float]]:
        """Mọi intent kèm xác suất, xếp giảm dần."""
        proba = self.classifier.predict_proba([text])[0]
        return sorted(((str(t), float(p)) for t, p in zip(self.classifier.classes_, proba)),
                      key=lambda tp: -tp[1])

    def _goi_y(self, xep_hang: list[tuple[str, float]]) -> list[str]:
        """Tối đa SO_GOI_Y chủ đề nên gợi ý khi hỏi lại (xác suất >= GOI_Y_MIN, bỏ chủ đề không hợp để gợi ý)."""
        hop_le = [t for t, p in xep_hang
                  if p >= GOI_Y_MIN and t in self.intents and t not in KHONG_GOI_Y
                  and not self.intents[t].get("chi_theo_tu_khoa")]
        return hop_le[:SO_GOI_Y]

    @staticmethod
    def _chon_goi_y(text_khong_dau: str, tags: list[str]) -> str | None:
        """Chủ đề người dùng chọn trong gợi ý vừa đưa ra: gõ số, gõ đúng tên chủ đề, hoặc "đúng" khi chỉ có 1."""
        cau = text_khong_dau.strip()
        m = _CHON_SO.match(cau)
        if m:
            i = int(m.group(1)) - 1
            return tags[i] if 0 <= i < len(tags) else None
        for t in tags:
            if cau in (normalize_no_accents(ten_chu_de(t)), normalize_no_accents(t.replace("_", " "))):
                return t
        if len(tags) == 1 and cau in _DONG_Y:
            return tags[0]
        return None

    def tra_loi_chu_de(self, tag: str, text_khong_dau: str, ctx: dict) -> str:
        """Câu trả lời của chủ đề `tag` cho câu hỏi `text_khong_dau` (followups nếu có từ khóa, không thì câu mẫu)."""
        ctx["last_intent"] = tag
        return self._followup(tag, text_khong_dau) or self._rng.choice(self.intents[tag]["responses"])

    def _followup(self, tag: str | None, text_khong_dau: str) -> str | None:
        """Câu trả lời trong followups của `tag` nếu câu có chứa từ khóa tương ứng."""
        for khoa, tra_loi in self._followups.get(tag, []):
            if _co_tu(text_khong_dau, khoa):
                return tra_loi
        return None

    def _hoi_dap(self, text_khong_dau: str) -> tuple[str, str] | None:
        """(tag, câu trả lời) của cặp hỏi–đáp giống câu hỏi nhất, nếu đủ giống (cosine >= QA_SIM)."""
        if self._qa_vec is None:
            return None
        # Vector TF-IDF đã chuẩn hóa L2 -> tích vô hướng chính là cosine
        diem = (self._qa_mat @ self._qa_vec.transform([text_khong_dau]).T).toarray().ravel()
        i = int(diem.argmax())
        return self._qa[i] if diem[i] >= QA_SIM else None

    @staticmethod
    def _la_cau_noi_tiep(text_khong_dau: str) -> bool:
        return len(text_khong_dau.split()) <= SHORT_WORDS or any(
            _co_tu(text_khong_dau, m) for m in FOLLOWUP_MARKERS
        )

    # ---- trả lời ----
    def reply(self, text: str, ctx: dict | None = None) -> str:
        """Câu trả lời cho `text`. `ctx` (dict của phiên) được cập nhật `last_intent`."""
        return dien_thoi_gian(self._reply(text, ctx))

    def _reply(self, text: str, ctx: dict | None = None) -> str:
        ctx = {} if ctx is None else ctx
        if not text or not text.strip():
            return EMPTY
        khong_dau = normalize_no_accents(text)
        # Câu chỉ có ký tự đặc biệt / emoji ("???", "👍"): không có chữ để hiểu, không ghi log cho đỡ nhiễu
        if not khong_dau:
            return EMPTY

        # Gợi ý chỉ có hiệu lực cho đúng câu kế tiếp: người dùng hỏi câu khác thì gợi ý cũ bị bỏ
        goi_y = ctx.pop("goi_y", None)
        if goi_y:
            chon = self._chon_goi_y(khong_dau, goi_y["tags"])
            if chon in self.intents:
                # Trả lời theo câu hỏi GỐC (để bắt được từ khóa followups), không theo câu "1" / "2"
                return self.tra_loi_chu_de(chon, goi_y["cau"], ctx)

        # 0. Câu gần giống một cặp hỏi–đáp đã được duyệt -> trả đúng câu trả lời đã dạy
        qa = self._hoi_dap(khong_dau)
        if qa:
            ctx["last_intent"] = qa[0]
            return qa[1]

        xep_hang = self.xep_hang(text)
        intent, prob = xep_hang[0]
        # Model cũ có thể còn intent đã bị đổi tên / xóa khỏi intents.json: coi như chưa hiểu
        if intent not in self.intents:
            self._log_unknown(text, intent, prob)
            return CLARIFY
        truoc = ctx.get("last_intent")

        # 1. Câu nối tiếp chủ đề trước: "còn thứ Bảy thì sao?" sau khi hỏi giờ làm việc
        if truoc and (prob < self.threshold or self._la_cau_noi_tiep(khong_dau)):
            tl = self._followup(truoc, khong_dau)
            if tl:
                return tl

        # 2. Không chắc -> hỏi lại (kèm gợi ý chủ đề nếu có chủ đề đủ khả năng), ghi log để bổ sung dữ liệu sau
        if prob < self.threshold:
            self._log_unknown(text, intent, prob)
            # Câu không có chữ cái ("1", "2" khi không có gợi ý nào đang chờ) thì không gợi ý chủ đề
            tags = self._goi_y(xep_hang) if re.search(r"[a-z]", khong_dau) else []
            if not tags:
                return CLARIFY
            ctx["goi_y"] = {"tags": tags, "cau": khong_dau}
            return cau_goi_y(tags)

        # 3. Chắc chắn -> câu trả lời cụ thể trong followups nếu có từ khóa, không thì câu mẫu.
        # Intent có "chi_theo_tu_khoa" (như hoi_tham) dễ hút câu ngoài lề ("giá vàng hôm nay"),
        # nên chỉ trả lời khi câu có từ khóa trong followups; không có thì hỏi lại như câu chưa hiểu.
        tl = self._followup(intent, khong_dau)
        if tl is None and self.intents[intent].get("chi_theo_tu_khoa"):
            self._log_unknown(text, intent, prob)
            return CLARIFY
        ctx["last_intent"] = intent
        return tl or self._rng.choice(self.intents[intent]["responses"])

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
