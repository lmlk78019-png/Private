import os
import fitz
import telebot
from deep_translator import GoogleTranslator
import arabic_reshaper
from bidi.algorithm import get_display

BOT_TOKEN = os.getenv("BOT_TOKEN", "ضع_توكن_البوت_هنا")
ARABIC_FONT_PATH = "Cairo-Regular.ttf"  # ضع ملف خط عربي بنفس المجلد
MEDIUM_GAP = 26.0  # مسافة متوسطة ثابتة تحت كل سطر

bot = telebot.TeleBot(BOT_TOKEN)
translator = GoogleTranslator(source="en", target="ar")
cache = {}


def shape_ar(text: str) -> str:
    return get_display(arabic_reshaper.reshape(text))


def translate_line(text: str) -> str:
    clean = " ".join(text.split()).strip()
    if not clean or not any(c.isalpha() for c in clean):
        return ""
    if clean in cache:
        return cache[clean]
    try:
        res = translator.translate(clean) or ""
        cache[clean] = res
        return res
    except Exception:
        return ""


def make_spaced_translated_pdf(in_path: str, out_path: str, gap: float = MEDIUM_GAP):
    doc = fitz.open(in_path)
    out = fitz.open()
    has_font = os.path.exists(ARABIC_FONT_PATH)
    ar_font = fitz.Font(fontfile=ARABIC_FONT_PATH) if has_font else None

    for page in doc:
        rect = page.rect
        lines = []

        for block in page.get_text("dict").get("blocks", []):
            if block.get("type") == 0:
                for line in block.get("lines", []):
                    txt = "".join(s.get("text", "") for s in line.get("spans", [])).strip()
                    if txt:
                        lines.append((line["bbox"], txt))

        lines.sort(key=lambda item: (item[0][1], item[0][0]))

        new_page = out.new_page(width=rect.width, height=rect.height)
        extra_y = 0.0

        for (x0, y0, x1, y1), txt in lines:
            h = max(6.0, y1 - y0)
            target_y = y0 + extra_y

            if target_y + h + gap > rect.height - 20.0:
                new_page = out.new_page(width=rect.width, height=rect.height)
                extra_y = -y0 + 30.0
                target_y = y0 + extra_y

            src = fitz.Rect(
                max(0.0, x0 - 1),
                max(0.0, y0 - 1),
                min(rect.width, x1 + 1),
                min(rect.height, y1 + 1),
            )
            dst = fitz.Rect(
                max(0.0, x0 - 1),
                max(0.0, target_y - 1),
                min(rect.width, x1 + 1),
                min(rect.height, target_y + h + 1),
            )
            new_page.show_pdf_page(dst, doc, page.number, clip=src)

            ar_txt = translate_line(txt)
            if ar_txt and has_font and ar_font:
                shaped = shape_ar(ar_txt)
                size = 9.0
                while size > 7.0 and ar_font.text_length(shaped, fontsize=size) > (rect.width - 50.0):
                    size -= 0.5
                ar_w = ar_font.text_length(shaped, fontsize=size)
                ar_x = max(25.0, min(rect.width - 25.0 - ar_w, x0))
                ar_y = min(rect.height - 10.0, target_y + h + (gap * 0.6))
                new_page.insert_text(
                    fitz.Point(ar_x, ar_y),
                    shaped,
                    fontname="ar",
                    fontfile=ARABIC_FONT_PATH,
                    fontsize=size,
                    color=(0.1, 0.3, 0.6),
                )

            extra_y += gap

    out.save(out_path)
    out.close()
    doc.close()


@bot.message_handler(commands=["start"])
def start(msg):
    bot.reply_to(
        msg,
        "أهلاً بك! أرسل ملف PDF إنكليزي وسأضيف مسافة متوسطة وترجمة عربية تحت كل سطر.",
    )


@bot.message_handler(content_types=["document"])
def handle_doc(msg):
    d = msg.document
    if not d.file_name or not d.file_name.lower().endswith(".pdf"):
        bot.reply_to(msg, "أرسل ملف PDF فقط.")
        return

    bot.reply_to(msg, "جاري المعالجة...")
    f_info = bot.get_file(d.file_id)
    data = bot.download_file(f_info.file_path)

    in_f = f"in_{msg.chat.id}_{d.file_name}"
    out_f = f"out_{d.file_name}"

    with open(in_f, "wb") as f:
        f.write(data)

    try:
        make_spaced_translated_pdf(in_f, out_f, MEDIUM_GAP)
        with open(out_f, "rb") as res_f:
            bot.send_document(msg.chat.id, res_f, caption="تمت الإضافة والترجمة بنجاح.")
    except Exception as e:
        bot.reply_to(msg, f"خطأ: {e}")
    finally:
        for p in (in_f, out_f):
            if os.path.exists(p):
                os.remove(p)


bot.infinity_polling()
