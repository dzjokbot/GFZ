import json
import telebot
from flask import Flask, request
import threading
from telebot import types
from aliexpress_api import AliexpressApi, models
import re
import os
from urllib.parse import urlparse, parse_qs
import urllib.parse
import requests
from dotenv import load_dotenv
import logging
from database import Database
import time

# تحميل متغيرات البيئة
load_dotenv()

# إعداد السجلات
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# الإعدادات
TELEGRAM_TOKEN_BOT = os.getenv('TELEGRAM_BOT_TOKEN')
ALIEXPRESS_API_PUBLIC = os.getenv('ALIEXPRESS_API_PUBLIC')
ALIEXPRESS_API_SECRET = os.getenv('ALIEXPRESS_API_SECRET')
WEBHOOK_URL = os.getenv('WEBHOOK_URL')
ADMIN_ID = os.getenv('ADMIN_ID')

# التحقق من الإعدادات
if not TELEGRAM_TOKEN_BOT:
    logger.error("TELEGRAM_BOT_TOKEN مفقود!")
    exit(1)

if not ALIEXPRESS_API_PUBLIC or not ALIEXPRESS_API_SECRET:
    logger.error("بيانات AliExpress API مفقودة!")
    exit(1)

# تهيئة البوت وقاعدة البيانات
bot = telebot.TeleBot(TELEGRAM_TOKEN_BOT)
db = Database()

# تهيئة AliExpress API
try:
    aliexpress = AliexpressApi(
        ALIEXPRESS_API_PUBLIC, 
        ALIEXPRESS_API_SECRET,
        models.Language.EN,
        models.Currency.USD,
        'default'
    )
    logger.info("AliExpress API initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize AliExpress API: {e}")
    exit(1)

# --- لوحات المفاتيح ---
def create_main_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    btn1 = types.InlineKeyboardButton("📢 القناة", url="https://t.me/xDealXpress")
    btn2 = types.InlineKeyboardButton("🆘 مساعدة", callback_data="help")
    keyboard.add(btn1, btn2)
    return keyboard

def create_links_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    btn = types.InlineKeyboardButton("❤️ المزيد من العروض ❤️", url="https://t.me/xDealXpress")
    keyboard.add(btn)
    return keyboard

# --- وظائف مساعدة ---
def resolve_full_redirect_chain(link):
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    try:
        response = requests.get(link, allow_redirects=True, timeout=10, headers=headers)
        return response.url
    except Exception as e:
        logger.error(f"خطأ في تتبع الرابط: {e}")
        return link

def extract_product_id(link):
    try:
        resolved_link = resolve_full_redirect_chain(link)
        patterns = [
            r'/item/(\d+)\.html',
            r'productIds=(\d+)',
            r'/(\d{13,})\.html',
            r'product/(\d+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, resolved_link)
            if match:
                return match.group(1)
        return None
    except Exception as e:
        logger.error(f"خطأ في استخراج معرف المنتج: {e}")
        return None

def get_product_details(product_id):
    try:
        product_details = aliexpress.get_products_details(
            [product_id], 
            fields=[
                "target_sale_price", "product_title", "product_main_image_url", 
                "target_original_price", "discount", "lastest_volume", 
                "evaluate_rate", "shop_title", "shop_id", "store_name", "shop_name"
            ]
        )
        if product_details:
            logger.info(f"Product Details Attributes: {dir(product_details[0])}")
            return product_details[0]
        return None
    except Exception as e:
        logger.error(f"خطأ في جلب تفاصيل المنتج: {e}")
        return None

# --- معالجات المسؤول ---
@bot.message_handler(commands=['admin', 'stats'])
def admin_stats(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        return

    users_count = db.get_users_count()
    today_searches, today_links = db.get_today_stats()
    
    stats_msg = f"""
📊 **إحصائيات البوت**

👥 **إجمالي المستخدمين:** {users_count}

📅 **نشاط اليوم:**
🔍 عمليات البحث: {today_searches}
🔗 الروابط التي تم إنشاؤها: {today_links}
    """
    bot.reply_to(message, stats_msg, parse_mode='Markdown')

@bot.message_handler(commands=['broadcast'])
def broadcast_message(message):
    if str(message.from_user.id) != str(ADMIN_ID):
        return

    msg_text = message.text.replace('/broadcast', '').strip()
    if not msg_text:
        bot.reply_to(message, "الاستخدام: /broadcast <الرسالة>")
        return

    users = db.get_all_users()
    sent_count = 0
    
    status_msg = bot.reply_to(message, f"🚀 جاري بدء البث لـ {len(users)} مستخدم...")
    
    for user_id in users:
        try:
            bot.send_message(user_id, msg_text)
            sent_count += 1
            time.sleep(0.05) # تجنب الحظر
        except Exception as e:
            logger.warning(f"فشل الإرسال للمستخدم {user_id}: {e}")
    
    bot.edit_message_text(f"✅ اكتمل البث!\nتم الإرسال لـ {sent_count}/{len(users)} مستخدم.", 
                          chat_id=message.chat.id, 
                          message_id=status_msg.message_id)

# --- معالجات المستخدم ---
@bot.message_handler(commands=['start'])
def welcome_user(message):
    # تسجيل المستخدم
    db.add_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    
    welcome_text = f"""
👋 **مرحباً {message.from_user.first_name}!**

أنا **xDealXpress Bot** 🤖
أساعدك في العثور على أفضل العروض وإنشاء روابط للمنتجات من AliExpress.

**كيفية الاستخدام:**
1️⃣ انسخ رابط أي منتج من AliExpress.
2️⃣ ألصقه هنا.
3️⃣ احصل على روابط العروض الخاصة بك! 💰

🚀 **جرب الآن! أرسل لي رابطاً.**
    """
    bot.send_message(message.chat.id, welcome_text, reply_markup=create_main_keyboard(), parse_mode='Markdown')

@bot.callback_query_handler(func=lambda call: call.data == "help")
def callback_help(call):
    help_text = """
🆘 **مركز المساعدة**

1. **البحث:** فقط أرسل أي رابط منتج من AliExpress.
2. **العروض:** سأقوم بإنشاء عروض العملات، السوبر، والحزم.
3. **مشاكل:** إذا لم يعمل الرابط، تأكد من أنه صفحة منتج صالحة.

📢 القناة: @xDealXpress
    """
    bot.edit_message_text(help_text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=create_main_keyboard(), parse_mode='Markdown')

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    # تجاهل الأوامر
    if message.text.startswith('/'):
        return

    # استخراج الروابط
    link_pattern = r'https?://[^\s]+'
    links = re.findall(link_pattern, message.text)
    
    if not links:
        bot.reply_to(message, "❌ الرجاء إرسال رابط AliExpress صالح.")
        return
    
    link = links[0]
    if 'aliexpress' not in link and 'ali.ski' not in link: # فحص بسيط
        bot.reply_to(message, "❌ لا يبدو هذا كرابط AliExpress.")
        return

    # تتبع البحث
    db.increment_stat('searches')
    
    # معالجة الرسالة
    wait_msg = bot.reply_to(message, "🔍 **جاري البحث عن أفضل العروض...**", parse_mode='Markdown')
    
    try:
        process_product(link, message, wait_msg.message_id)
    except Exception as e:
        logger.error(f"خطأ في معالجة الرابط: {e}")
        bot.edit_message_text("❌ حدث خطأ أثناء معالجة الرابط.", chat_id=message.chat.id, message_id=wait_msg.message_id)

def process_product(link, message, wait_msg_id):
    product_id = extract_product_id(link)
    if not product_id:
        bot.edit_message_text("❌ لم يتم العثور على معرف المنتج. يرجى التحقق من الرابط.", chat_id=message.chat.id, message_id=wait_msg_id)
        return

    product_details = get_product_details(product_id)
    if not product_details:
        bot.edit_message_text("❌ تعذر جلب تفاصيل المنتج.", chat_id=message.chat.id, message_id=wait_msg_id)
        return

    # إنشاء الروابط
    encoded_link = urllib.parse.quote(link, safe='')
    base_share = "https://star.aliexpress.com/share/share.htm?redirectUrl="
    
    links_map = {
        "💰 عرض العملات": f"https://m.aliexpress.com/p/coin-index/index.html?productIds={product_id}",
        "📦 عرض الحزمة": f"{base_share}{encoded_link}?sourceType=560",
        "💎 عرض السوبر": f"{base_share}{encoded_link}?sourceType=562",
        "🔥 عرض محدود": f"{base_share}{encoded_link}?sourceType=561"
    }
    
    generated_links = {}
    urls_to_convert = list(links_map.values())
    
    try:
        # تحويل الروابط دفعة واحدة لتسريع العملية
        affiliate_links = aliexpress.get_affiliate_links(urls_to_convert)
        
        # ربط الروابط الناتجة بالعناوين الأصلية
        if affiliate_links:
            for aff_link in affiliate_links:
                # البحث عن العنوان المناسب لهذا الرابط
                for name, original_url in links_map.items():
                    if original_url == aff_link.source_value:
                        generated_links[name] = aff_link.promotion_link
                        break
    except Exception as e:
        logger.error(f"خطأ في إنشاء روابط الإحالة: {e}")
        # يمكننا الاستمرار وعرض المنتج بدون روابط أو محاولة فردية إذا لزم الأمر

    # تتبع الروابط
    if generated_links:
        db.increment_stat('links_generated')

    # تنسيق الرسالة
    price = product_details.target_sale_price
    orig_price = getattr(product_details, 'target_original_price', None)
    discount = getattr(product_details, 'discount', None)
    
    # بيانات المبيعات والتقييم فقط (تم حذف اسم المتجر)
    sales = getattr(product_details, 'lastest_volume', 0)
    rating = getattr(product_details, 'evaluate_rate', '0.0')
    
    title = product_details.product_title
    image_url = product_details.product_main_image_url

    msg = f"🛍️ **{title}**\n\n"
    msg += f"⭐ **التقييم:** {rating} | 📦 **المبيعات:** {sales}\n\n"
    
    msg += f"💵 **السعر:** ${price}"
    if orig_price:
        msg += f" ~(${orig_price})~"
    if discount:
        msg += f" | 🔥 **خصم {discount}**"
    msg += "\n\n"
    
    if generated_links:
        msg += "👇 **العروض الحصرية:**\n"
        for name, link in generated_links.items():
            msg += f"{name}: [اضغط هنا]({link})\n"
    else:
        msg += "⚠️ لم يتم العثور على عروض خاصة، ولكن هذا هو المنتج.\n"

    msg += "\n🤖 @xDealXpressBot"

    # إرسال النتيجة
    bot.delete_message(message.chat.id, wait_msg_id)
    bot.send_photo(
        message.chat.id, 
        image_url, 
        caption=msg, 
        parse_mode='Markdown', 
        reply_markup=create_links_keyboard()
    )

# --- Flask / Webhook ---
app = Flask(__name__)

@app.route('/')
def index():
    return "البوت يعمل!"

@app.route('/webhook', methods=['POST'])
def webhook():
    if request.headers.get('content-type') == 'application/json':
        json_string = request.get_data().decode('utf-8')
        update = telebot.types.Update.de_json(json_string)
        bot.process_new_updates([update])
        return 'OK', 200
    return 'Bad Request', 400

def run_flask():
    app.run(host='0.0.0.0', port=5000, debug=False)

if __name__ == "__main__":
    logger.info("Bot is starting...")
    
    if WEBHOOK_URL:
        logger.info("Mode: Webhook")
        flask_thread = threading.Thread(target=run_flask)
        flask_thread.daemon = True
        flask_thread.start()
        
        bot.remove_webhook()
        bot.set_webhook(url=WEBHOOK_URL)
        
        while True:
            time.sleep(1)
    else:
        logger.info("Mode: Polling")
        bot.remove_webhook()
        bot.infinity_polling()