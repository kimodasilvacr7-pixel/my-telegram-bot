import os
import time
import smtplib
import asyncio
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Dict, List, Tuple, Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ConversationHandler, CallbackContext
)
from telegram.error import BadRequest

# ========== الاعدادات ==========
TOKEN = "8617677452:AAEV6N49F1-M6IWC6wfWJMMX_m3PKQB0Q7Q"
ADMIN_ID = 7779584407

# قنوات الاشتراك الاجباري
REQUIRED_CHANNELS = [
    {"username": "@sirocket", "url": "https://t.me/sirocket"},
    {"username": "@Quran_Yotla", "url": "https://t.me/Quran_Yotla"}
]

# ========== الثوابت ==========
USERS_FILE = "allowed_users.json"
DATA_FILE = "user_data_backup.json"
STATE_TIMEOUT = 300

# ========== دوال مساعدة ==========
def load_json_file(filepath: str, default=None):
    if default is None:
        default = {}
    try:
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data if data else default
    except (json.JSONDecodeError, IOError) as e:
        print(f"خطأ في تحميل {filepath}: {e}")
    return default

def save_json_file(filepath: str, data) -> bool:
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except IOError as e:
        print(f"خطأ في حفظ {filepath}: {e}")
        return False

# ========== إدارة البيانات ==========
ALLOWED_USERS = load_json_file(USERS_FILE, [])
scheduled_tasks = load_json_file("scheduled_tasks.json", {})

def load_user_data() -> dict:
    return load_json_file(DATA_FILE, {})

def save_user_data(data: dict):
    save_json_file(DATA_FILE, data)

user_data = load_user_data()
user_state: Dict[int, Optional[int]] = {}
stop_sending: Dict[int, bool] = {}
pause_sending: Dict[int, bool] = {}

# ========== حالات المحادثة ==========
(EMAIL_SUPPORT, EMAIL_SENDER, SUBJECT, MESSAGE_BODY,
 INTERVAL, MAX_MSG, FORMAT_TYPE) = range(7)

# ========== دوال الإيميل ==========
async def send_single_email_async(sender_email: str, app_password: str, support_emails: List[str],
                                   subject: str, body: str, format_type: str = "plain") -> Tuple[bool, str]:
    return await asyncio.to_thread(
        send_single_email_sync,
        sender_email, app_password, support_emails, subject, body, format_type
    )

def send_single_email_sync(sender_email: str, app_password: str, support_emails: List[str],
                            subject: str, body: str, format_type: str = "plain") -> Tuple[bool, str]:
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = sender_email
        msg['To'] = ", ".join(support_emails)
        msg['Subject'] = subject

        if format_type == "html":
            msg.attach(MIMEText(body, 'html', 'utf-8'))
        else:
            msg.attach(MIMEText(body, 'plain', 'utf-8'))

        with smtplib.SMTP('smtp.gmail.com', 587, timeout=30) as server:
            server.starttls()
            server.login(sender_email, app_password)
            server.send_message(msg)

        return True, "تم الإرسال"
    except smtplib.SMTPAuthenticationError:
        return False, "فشل المصادقة"
    except smtplib.SMTPServerDisconnected:
        return False, "انقطع الاتصال"
    except smtplib.SMTPException as e:
        return False, f"خطأ: {str(e)[:100]}"
    except Exception as e:
        return False, f"خطأ غير متوقع: {str(e)[:100]}"

# ========== دوال الاشتراك الاجباري ==========
async def check_subscription(user_id: int, context: CallbackContext) -> bool:
    """التحقق من الاشتراك في جميع القنوات المطلوبة"""
    for channel in REQUIRED_CHANNELS:
        try:
            chat_member = await context.bot.get_chat_member(
                chat_id=channel["username"],
                user_id=user_id
            )
            if chat_member.status in ['left', 'kicked', 'restricted']:
                return False
        except BadRequest:
            # إذا لم يملك البوت صلاحية كافية، نعتبره غير مشترك
            return False
        except Exception as e:
            print(f"خطأ في التحقق من {channel['username']}: {e}")
            return False
    return True

async def show_subscription_message(update: Update, context: CallbackContext):
    """عرض رسالة الاشتراك الاجباري"""
    keyboard = []
    for channel in REQUIRED_CHANNELS:
        keyboard.append([InlineKeyboardButton(
            f"اشترك في {channel['username']}",
            url=channel['url'],
            style='primary'
        )])
    keyboard.append([InlineKeyboardButton("تحقق من الاشتراك", callback_data='check_subscription', style='success')])
    keyboard.append([InlineKeyboardButton("قناة البوت", url='https://t.me/Quran_Yotla')])

    reply_markup = InlineKeyboardMarkup(keyboard)
    message_text = (
        "⚠️ تنبيه هام - الاشتراك الاجباري\n\n"
        "يجب الاشتراك في القنوات التالية:\n\n"
        f"• {REQUIRED_CHANNELS[0]['username']}\n"
        f"• {REQUIRED_CHANNELS[1]['username']}\n\n"
        "بعد الاشتراك اضغط على زر التحقق ✅"
    )

    try:
        if update.callback_query:
            await update.callback_query.edit_message_text(message_text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(message_text, reply_markup=reply_markup)
    except Exception as e:
        print(f"خطأ في عرض رسالة الاشتراك: {e}")

async def check_subscription_callback(update: Update, context: CallbackContext):
    """معالجة التحقق من الاشتراك"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if await check_subscription(user_id, context):
        await query.edit_message_text("✅ تم التحقق من الاشتراك بنجاح")
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")
    else:
        # إعادة عرض رسالة الاشتراك مع تنبيه
        await show_subscription_message(update, context)

# ========== دوال البوت ==========
async def show_main_menu(update: Update, user_id: int, message_text: str = None):
    """عرض القائمة الرئيسية بالألوان المطلوبة"""
    keyboard = [
        [InlineKeyboardButton("ايميل الدعم", callback_data='set_support', style='primary'),
         InlineKeyboardButton("اضافة ايميل", callback_data='set_sender', style='primary')],
        [InlineKeyboardButton("عرض الايميلات", callback_data='show_emails', style='primary'),
         InlineKeyboardButton("الموضوع", callback_data='set_subject', style='primary')],
        [InlineKeyboardButton("الكليشة", callback_data='set_body', style='primary'),
         InlineKeyboardButton("نوع التنسيق", callback_data='set_format', style='primary')],
        [InlineKeyboardButton("الثواني", callback_data='set_interval', style='primary'),
         InlineKeyboardButton("عدد الرسايل", callback_data='set_max', style='primary')],
        [InlineKeyboardButton("بدء الارسال", callback_data='start_send', style='success')],
        [InlineKeyboardButton("المعلومات", callback_data='show_info', style='primary')],
        [InlineKeyboardButton("مسح الكل", callback_data='clear_all', style='danger')],
        [InlineKeyboardButton("قناة البوت", url='https://t.me/Quran_Yotla')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    msg_text = message_text or "القائمة الرئيسية\nاختر العملية المطلوبة:"

    try:
        if update.callback_query:
            await update.callback_query.edit_message_text(msg_text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(msg_text, reply_markup=reply_markup)
    except Exception as e:
        print(f"خطأ في عرض القائمة: {e}")

async def start(update: Update, context: CallbackContext):
    """بدء البوت"""
    user_id = update.effective_user.id

    if user_id not in ALLOWED_USERS:
        ALLOWED_USERS.append(user_id)
        save_json_file(USERS_FILE, ALLOWED_USERS)

    # التحقق من الاشتراك أولاً
    if await check_subscription(user_id, context):
        await show_main_menu(update, user_id, "بوت الشد الخارجي\nاضبط الاعدادات من الأزرار:")
    else:
        await show_subscription_message(update, context)

async def stop_sending_handler(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    stop_sending[user_id] = True
    await query.edit_message_text("⏹️ جاري ايقاف عملية الارسال...")

async def pause_sending_handler(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    pause_sending[user_id] = True
    await query.edit_message_text("⏸️ تم الايقاف المؤقت. اضغط على استكمال للمتابعة.")

async def resume_sending_handler(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    pause_sending[user_id] = False
    await query.edit_message_text("▶️ جاري استكمال عملية الارسال...")

async def start_sending_process(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    # تأكيد الاشتراك قبل البدء
    if not await check_subscription(user_id, context):
        await show_subscription_message(update, context)
        return

    data = user_data.get(str(user_id), {})

    support_list = data.get('support', [])
    sender_raw = data.get('sender', '')
    subject = data.get('subject', '')
    body = data.get('body', '')
    interval = int(data.get('interval', 5))
    max_per_sender = int(data.get('max_msg', 50))
    format_type = data.get('format', 'plain')

    if not all([support_list, sender_raw, subject, body]):
        missing = []
        if not support_list: missing.append("ايميل الدعم")
        if not sender_raw: missing.append("ايميلات الشد")
        if not subject: missing.append("الموضوع")
        if not body: missing.append("الكليشة")

        await query.edit_message_text(
            "❌ بيانات ناقصة:\n" +
            "\n".join([f"• {item}" for item in missing]) +
            "\n\n⚠️ أكمل جميع الحقول أولاً."
        )
        await asyncio.sleep(2)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")
        return

    senders = []
    for line in sender_raw.split('\n'):
        line = line.strip()
        if ':' in line:
            parts = line.split(':', 1)
            email = parts[0].strip()
            pwd = parts[1].strip()
            if email and pwd:
                senders.append((email, pwd))

    if not senders:
        await query.edit_message_text("❌ لا توجد ايميلات صالحة للإرسال.")
        await asyncio.sleep(2)
        return

    stop_sending[user_id] = False
    pause_sending[user_id] = False

    await query.edit_message_text("🚀 بدء تنفيذ عملية الشد...")

    total_stats = {
        'total_sent': 0,
        'total_failed': 0,
        'auth_failed': 0,
        'blocked': 0,
        'completed_senders': 0,
        'sender_details': {}
    }

    start_time = datetime.now()

    keyboard = [
        [InlineKeyboardButton("ايقاف الارسال", callback_data='stop_sending', style='danger')],
        [InlineKeyboardButton("ايقاف مؤقت", callback_data='pause_sending', style='primary'),
         InlineKeyboardButton("استكمال", callback_data='resume_sending', style='success')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    status_message = await context.bot.send_message(
        chat_id=user_id,
        text="⏰ جاري تجهيز الارسال...",
        reply_markup=reply_markup
    )

    for idx, (s_email, s_pass) in enumerate(senders, 1):
        if stop_sending.get(user_id, False):
            break

        while pause_sending.get(user_id, False):
            await asyncio.sleep(1)
            if stop_sending.get(user_id, False):
                break

        if stop_sending.get(user_id, False):
            break

        sender_stat = {'sent': 0, 'failed': 0, 'status': 'نشط', 'blocked': False}
        total_stats['sender_details'][s_email] = sender_stat

        for i in range(max_per_sender):
            if stop_sending.get(user_id, False):
                break

            while pause_sending.get(user_id, False):
                await asyncio.sleep(1)
                if stop_sending.get(user_id, False):
                    break

            if stop_sending.get(user_id, False):
                break

            elapsed = str(datetime.now() - start_time).split('.')[0]
            progress = ((i + 1) / max_per_sender) * 100

            pause_status = "متوقف مؤقتاً" if pause_sending.get(user_id, False) else "جاري الارسال"

            live_text = f"""
📊 عملية الارسال جارية...

الحالة: {pause_status}
⏰ الوقت المنقضي: {elapsed}
📨 الايميل الحالي: {s_email} ({i+1}/{max_per_sender})
✅ التقدم: {progress:.1f}%

📈 احصائيات:
✅ اجمالي مرسل: {total_stats['total_sent']}
❌ اجمالي فشل: {total_stats['total_failed']}
🔑 فشل مصادقة: {total_stats['auth_failed']}
"""
            try:
                await status_message.edit_text(live_text, reply_markup=reply_markup)
            except Exception:
                pass

            success, reason = await send_single_email_async(
                s_email, s_pass, support_list, subject, body, format_type
            )

            if success:
                total_stats['total_sent'] += 1
                sender_stat['sent'] += 1
            else:
                total_stats['total_failed'] += 1
                sender_stat['failed'] += 1
                if "مصادقة" in reason:
                    total_stats['auth_failed'] += 1
                    sender_stat['status'] = 'محظور'
                    sender_stat['blocked'] = True
                    break
                elif "انقطع" in reason:
                    sender_stat['status'] = 'محظور'
                    sender_stat['blocked'] = True
                    break

            await asyncio.sleep(interval)

        if stop_sending.get(user_id, False):
            break

        if sender_stat['blocked']:
            total_stats['blocked'] += 1
        else:
            total_stats['completed_senders'] += 1

    stop_sending.pop(user_id, None)
    pause_sending.pop(user_id, None)

    end_time = datetime.now()
    total_time = str(end_time - start_time).split('.')[0]
    total_senders = len(senders)

    details_text = ""
    for em, st in total_stats['sender_details'].items():
        status = "مكتمل" if not st['blocked'] else "محظور"
        details_text += f"• {em}: {status} ({st['sent']}/{max_per_sender})\n"

    final_report = f"""
✅ انتهت عملية الارسال

📊 النتائج النهائية (الوقت: {total_time}):
✅ اجمالي المرسل: {total_stats['total_sent']}
❌ اجمالي الفشل: {total_stats['total_failed']}
🔑 منها فشل مصادقة: {total_stats['auth_failed']}
📨 ايميلات مكتملة: {total_stats['completed_senders']}/{total_senders}
🚫 ايميلات محظورة: {total_stats['blocked']}/{total_senders}

تفاصيل الحالة:
{details_text}
"""
    await context.bot.send_message(chat_id=user_id, text=final_report)
    await status_message.delete()
    await show_main_menu(update, user_id, "✅ تمت العملية.\nالقائمة الرئيسية:")

async def button_handler(update: Update, context: CallbackContext):
    """معالجة أزرار القائمة"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    # التحقق من الاشتراك قبل أي عملية
    if query.data != 'check_subscription' and not await check_subscription(user_id, context):
        await show_subscription_message(update, context)
        return

    data = query.data

    if data == 'check_subscription':
        return await check_subscription_callback(update, context)

    elif data == 'set_support':
        user_state[user_id] = EMAIL_SUPPORT
        await query.edit_message_text(
            "📧 أدخل ايميل الدعم:\n\n"
            "اذا ايميل واحد:\n"
            "stopCA@telegram.org\n\n"
            "اذا عدة ايميلات:\n"
            "abuse@telegram.org\n"
            "support@telegram.org"
        )
        return EMAIL_SUPPORT

    elif data == 'set_sender':
        user_state[user_id] = EMAIL_SENDER
        await query.edit_message_text(
            "➕ أدخل ايميلات الشد مع كلمة مرور التطبيقات:\n\n"
            "example@gmail.com:xxxx xxxx xxxx xxxx\n\n"
            "يمكنك اضافة أكثر من ايميل بوضع كل ايميل في سطر."
        )
        return EMAIL_SENDER

    elif data == 'show_emails':
        raw = user_data.get(str(user_id), {}).get('sender', '')
        if raw:
            lines = raw.split('\n')
            emails_only = []
            for line in lines:
                if ':' in line:
                    emails_only.append(f"📨 {line.split(':')[0].strip()}")
            display = '\n'.join(emails_only) if emails_only else "لا يوجد ايميلات"
        else:
            display = "لا يوجد ايميلات مضافة"
        await query.edit_message_text(f"📋 الايميلات المسجلة:\n{display}")
        await asyncio.sleep(2)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")
        return

    elif data == 'show_info':
        data_dict = user_data.get(str(user_id), {})
        support_emails = '\n'.join(data_dict.get('support', [])) if data_dict.get('support') else "لم يتم الإدخال"

        sender_raw = data_dict.get('sender', '')
        if sender_raw:
            lines = sender_raw.split('\n')
            sender_count = sum(1 for line in lines if ':' in line)
            sender_display = f"{sender_count} ايميل"
        else:
            sender_display = "لم يتم الإدخال"

        subject = data_dict.get('subject', 'لم يتم الإدخال')
        body = data_dict.get('body', 'لم يتم الإدخال')
        if body != 'لم يتم الإدخال':
            body = body[:100] + "..." if len(body) > 100 else body

        interval = data_dict.get('interval', '5 (افتراضي)')
        max_msg = data_dict.get('max_msg', '50 (افتراضي)')
        format_type = data_dict.get('format', 'plain')

        info_text = f"""
ℹ️ المعلومات المدخلة:

📧 ايميل الدعم:
{support_emails}

➕ ايميلات الشد:
{sender_display}

📝 الموضوع:
{subject}

💬 الكليشة:
{body}

📄 نوع التنسيق: {format_type}
⏱️ الفاصل الزمني: {interval}
🔢 عدد الرسايل: {max_msg}
"""
        await query.edit_message_text(info_text)
        await asyncio.sleep(3)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")
        return

    elif data == 'set_subject':
        user_state[user_id] = SUBJECT
        await query.edit_message_text("📝 أدخل موضوع الرسالة:")
        return SUBJECT

    elif data == 'set_body':
        user_state[user_id] = MESSAGE_BODY
        await query.edit_message_text(
            "💬 أدخل الكليشة أو محتوى الرسالة:\n\n"
            "يمكنك استخدام تنسيق HTML:\n"
            "<b>نص عريض</b>\n"
            "<i>نص مائل</i>\n"
            "<u>نص مسطر</u>\n"
            "<a href='https://example.com'>رابط</a>"
        )
        return MESSAGE_BODY

    elif data == 'set_format':
        user_state[user_id] = FORMAT_TYPE
        keyboard = [
            [InlineKeyboardButton("📄 نص عادي", callback_data='format_plain', style='primary'),
             InlineKeyboardButton("🌐 HTML", callback_data='format_html', style='primary')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("📄 اختر نوع تنسيق الرسالة:", reply_markup=reply_markup)
        return FORMAT_TYPE

    elif data in ['format_plain', 'format_html']:
        format_type = 'plain' if data == 'format_plain' else 'html'
        if str(user_id) not in user_data:
            user_data[str(user_id)] = {}
        user_data[str(user_id)]['format'] = format_type
        save_user_data(user_data)
        await query.edit_message_text(f"✅ تم تحديد نوع التنسيق: {format_type}")
        user_state.pop(user_id, None)
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")
        return

    elif data == 'set_interval':
        user_state[user_id] = INTERVAL
        await query.edit_message_text("⏱️ أدخل عدد الثواني بين كل رسالة (1-60):")
        return INTERVAL

    elif data == 'set_max':
        user_state[user_id] = MAX_MSG
        await query.edit_message_text("🔢 أدخل عدد الرسائل لكل ايميل (1-1000):")
        return MAX_MSG

    elif data == 'clear_all':
        if str(user_id) in user_data:
            del user_data[str(user_id)]
            save_user_data(user_data)
        await query.edit_message_text("🗑️ تم مسح كل المعلومات.")
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")
        return

    elif data == 'start_send':
        return await start_sending_process(update, context)

    elif data == 'stop_sending':
        return await stop_sending_handler(update, context)

    elif data == 'pause_sending':
        return await pause_sending_handler(update, context)

    elif data == 'resume_sending':
        return await resume_sending_handler(update, context)

    await show_main_menu(update, user_id, "القائمة الرئيسية:")

async def receive_text(update: Update, context: CallbackContext):
    user_id = update.message.from_user.id

    if not await check_subscription(user_id, context):
        await show_subscription_message(update, context)
        return

    state = user_state.get(user_id)

    if state is None:
        await update.message.reply_text("⚠️ اضغط /start للبدء.")
        return

    text = update.message.text.strip()

    if str(user_id) not in user_data:
        user_data[str(user_id)] = {}

    if state == EMAIL_SUPPORT:
        user_data[str(user_id)]['support'] = [e.strip() for e in text.split('\n') if e.strip()]
        save_user_data(user_data)
        count = len(user_data[str(user_id)]['support'])
        await update.message.reply_text(f"✅ تم تسجيل {count} ايميل دعم.")
        user_state.pop(user_id, None)
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")

    elif state == EMAIL_SENDER:
        user_data[str(user_id)]['sender'] = text
        save_user_data(user_data)
        lines = text.split('\n')
        email_count = sum(1 for line in lines if ':' in line)
        await update.message.reply_text(f"✅ تم تسجيل {email_count} ايميل شد.")
        user_state.pop(user_id, None)
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")

    elif state == SUBJECT:
        user_data[str(user_id)]['subject'] = text
        save_user_data(user_data)
        await update.message.reply_text("✅ تم حفظ الموضوع.")
        user_state.pop(user_id, None)
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")

    elif state == MESSAGE_BODY:
        user_data[str(user_id)]['body'] = text
        save_user_data(user_data)
        await update.message.reply_text(f"✅ تم حفظ الكليشة ({len(text)} حرف).")
        user_state.pop(user_id, None)
        await asyncio.sleep(1)
        await show_main_menu(update, user_id, "القائمة الرئيسية:")

    elif state == INTERVAL:
        if text.isdigit() and 1 <= int(text) <= 60:
            user_data[str(user_id)]['interval'] = text
            save_user_data(user_data)
            await update.message.reply_text(f"✅ تم ضبط الفاصل: {text} ثانية.")
            user_state.pop(user_id, None)
            await asyncio.sleep(1)
            await show_main_menu(update, user_id, "القائمة الرئيسية:")
        else:
            await update.message.reply_text("❌ أدخل رقم صحيح بين 1 و 60.")
            return state

    elif state == MAX_MSG:
        if text.isdigit() and 1 <= int(text) <= 1000:
            user_data[str(user_id)]['max_msg'] = text
            save_user_data(user_data)
            await update.message.reply_text(f"✅ تم تحديد {text} رسالة لكل ايميل.")
            user_state.pop(user_id, None)
            await asyncio.sleep(1)
            await show_main_menu(update, user_id, "القائمة الرئيسية:")
        else:
            await update.message.reply_text("❌ أدخل رقم صحيح بين 1 و 1000.")
            return state

async def timeout_handler(update: Update, context: CallbackContext):
    user_id = update.effective_user.id if update.effective_user else None
    if user_id:
        user_state.pop(user_id, None)
        await update.message.reply_text("⚠️ انتهت مهلة الادخال. اضغط /start للبدء من جديد.")

async def error_handler(update: object, context: CallbackContext) -> None:
    print(f"حدث خطأ: {context.error}")
    if update and isinstance(update, Update):
        user_id = update.effective_user.id if update.effective_user else None
        if user_id:
            user_state.pop(user_id, None)

async def main_async():
    """تشغيل البوت"""
    app = Application.builder().token(TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(button_handler, pattern='^(?!format_plain|format_html).*$')],
        states={
            EMAIL_SUPPORT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)],
            EMAIL_SENDER: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)],
            SUBJECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)],
            MESSAGE_BODY: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)],
            INTERVAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)],
            MAX_MSG: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)],
            FORMAT_TYPE: [CallbackQueryHandler(button_handler, pattern='^format_(plain|html)$')],
        },
        fallbacks=[CommandHandler('start', start)],
        conversation_timeout=STATE_TIMEOUT
    )

    app.add_handler(CommandHandler('start', start))
    app.add_handler(CallbackQueryHandler(check_subscription_callback, pattern='^check_subscription$'))
    app.add_handler(CallbackQueryHandler(stop_sending_handler, pattern='^stop_sending$'))
    app.add_handler(CallbackQueryHandler(pause_sending_handler, pattern='^pause_sending$'))
    app.add_handler(CallbackQueryHandler(resume_sending_handler, pattern='^resume_sending$'))
    app.add_handler(conv_handler)
    app.add_error_handler(error_handler)

    print("=" * 50)
    print("✅ البوت يعمل بنجاح...")
    print(f"👑 الأدمن: {ADMIN_ID}")
    print(f"📢 الاشتراك الاجباري: {[ch['username'] for ch in REQUIRED_CHANNELS]}")
    print("=" * 50)

    await app.initialize()
    await app.start()
    await app.updater.start_polling()

    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\n🔴 جاري ايقاف البوت...")
        await app.updater.stop()
        await app.stop()
        await app.shutdown()

def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\n⏹️ تم ايقاف البوت")
    except Exception as e:
        print(f"❌ خطأ غير متوقع: {e}")

if __name__ == '__main__':
    main()