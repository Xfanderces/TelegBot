import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from zoneinfo import ZoneInfo
from telebot import TeleBot
from bottoken import TOKEN
import json
import os
import time

# ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ
user_schedules = {}
notes = {}
user_states = {}
current_day_states = {}


def save_user_schedules():
    try:
        with open('user_schedules.json', 'w', encoding='utf-8') as f:
            json.dump(user_schedules, f, ensure_ascii=False, indent=2)
    except:
        pass


def load_user_schedules():
    global user_schedules
    try:
        if os.path.exists('user_schedules.json'):
            with open('user_schedules.json', 'r', encoding='utf-8') as f:
                user_schedules.update(json.load(f))
    except:
        pass


def save_notes():
    try:
        with open('notes.json', 'w', encoding='utf-8') as f:
            json.dump(notes, f, ensure_ascii=False, indent=2)
    except:
        pass


# ЗАГРУЗКА
load_user_schedules()
try:
    notes_file = "notes.json"
    if os.path.exists(notes_file):
        with open(notes_file, 'r', encoding='utf-8') as f:
            notes = json.load(f)
except:
    notes = {}

bot = TeleBot(TOKEN)
scheduler = BackgroundScheduler()
scheduler.start()
TOMSK_TZ = ZoneInfo("Asia/Tomsk")

days = {1: "Понедельник", 2: "Вторник", 3: "Среда", 4: "Четверг", 5: "Пятница", 6: "Суббота", 7: "Воскресенье"}
day_emojis = {"Понедельник": "🌞", "Вторник": "🌻", "Среда": "🌈", "Четверг": "🌟", "Пятница": "🔥", "Суббота": "🍀",
              "Воскресенье": "🌙"}
days_list = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


def get_tomsk_time():
    return datetime.datetime.now(TOMSK_TZ)


def get_user_schedule(user_id):
    if user_id not in user_schedules or not user_schedules[user_id]: return {}, {}
    user_data = user_schedules[user_id]
    return user_data.get('lessons', {}), user_data.get('extra_lessons', {})


def get_remaining_days_buttons(user_id):
    markup = InlineKeyboardMarkup(row_width=1)
    lessons, _ = get_user_schedule(user_id)
    for day_name in days_list:
        if day_name not in lessons or not lessons[day_name]:
            emoji = day_emojis[day_name]
            markup.add(InlineKeyboardButton(f"{day_name}{emoji}", callback_data=f"day_{day_name}"))
    markup.add(InlineKeyboardButton("✅ Готово!", callback_data="schedule_done"))
    return markup


def check_reminders():
    now = get_tomsk_time()
    for note_id, note_data in list(notes.items()):
        reminder_iso = note_data.get('reminder_time', '')
        if not reminder_iso:
            continue
        try:
            reminder_time = datetime.datetime.fromisoformat(reminder_iso)
        except ValueError:
            continue

        if abs((now - reminder_time).total_seconds()) <= 60:
            user_id = note_data.get('user_id')
            if user_id:
                bot.send_message(user_id, f"🔔 <b>Напоминание!</b>\n{note_data['text']}", parse_mode='Markdown')
            delete_time = now + datetime.timedelta(minutes=5)
            scheduler.add_job(lambda nid=note_id: delete_note(nid), 'date', run_date=delete_time)
            del notes[note_id]
            save_notes()


def delete_note(note_id):
    if note_id in notes:
        del notes[note_id]
        save_notes()


def check_extra_lessons():
    now = get_tomsk_time()
    day_name = days[now.isoweekday()]
    for user_id, user_data in user_schedules.items():
        extras = user_data.get("extra_lessons", {})
        lesson_times = extras.get(day_name, [])
        for lesson in lesson_times:
            lesson_time_str = lesson["time"]
            lesson_datetime = datetime.datetime.combine(now.date(),
                                                        datetime.datetime.strptime(lesson_time_str, "%H:%M").time(),
                                                        tzinfo=TOMSK_TZ)
            reminder_time = lesson_datetime - datetime.timedelta(minutes=40)
            if now.hour == reminder_time.hour and now.minute == reminder_time.minute:
                bot.send_message(user_id, f"⏰ <b>Напоминание!</b> Через 40 минут: {lesson['name']} в {lesson_time_str}",
                                 parse_mode='Markdown')


scheduler.add_job(check_extra_lessons, 'interval', minutes=1)
scheduler.add_job(check_reminders, 'interval', minutes=1)


# 🔥 ОСНОВНЫЕ ОБРАБОТЧИКИ
@bot.message_handler(commands=['start'])
def start_message(message):
    user_id = message.from_user.id
    # 🔥 ПРОВЕРКА: есть ли расписание?
    if user_id in user_schedules and user_schedules[user_id].get('lessons'):
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
        markup.row(KeyboardButton("📅 Расписание на неделю"))
        markup.row(KeyboardButton("📆Расписание на число--"), KeyboardButton("🕓Расписание на завтра"))
        markup.row(KeyboardButton("💼Расписание на сегодня"))
        markup.row(KeyboardButton("Создать свое расписание✨"))
        bot.send_message(message.chat.id,
                         "👋 Привет! Я бот-планировщик 📅\nДобавь свое расписание и оно будет всегда под рукой! а я буду напоминать тебе про твои дела😊✨",
                         reply_markup=markup)
    else:
        # 🔥 ПЕРВЫЙ ЗАПУСК - ТОЛЬКО СОЗДАНИЕ!
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(KeyboardButton("Создать свое расписание✨"))
        bot.send_message(message.chat.id, "👋 Привет! Я бот-планировщик 📅\nДобавь свое расписание и оно будет всегда под рукой! а я буду напоминать тебе про твои дела😊✨",
                         reply_markup=markup)


@bot.message_handler(func=lambda m: m.text == "📅 Расписание на неделю")
def week_schedule(message):
    user_id = message.from_user.id
    lessons, extras = get_user_schedule(user_id)

    for day_name in days_list:
        text = f"📚Рассписание на <b>{day_name}</b>:\n\n"
        if day_name in lessons and lessons[day_name]:
            for i, lesson in enumerate(lessons[day_name], 1):
                text += f"{i}Урок. <b>{lesson}</b>\n"
        else:
            text += "❌ Расписания на этот день нету\n"

        if day_name in extras and extras[day_name]:
            text += "\n🕶 <b>Доп. занятия:</b>\n"
            for extra in extras[day_name]:
                text += f"• <i>{extra['name']} {extra['time']}</i>\n"

        markup = InlineKeyboardMarkup().add(InlineKeyboardButton("✏️ Редактировать", callback_data=f"edit_{day_name}"))
        bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='HTML')

    bot.send_message(message.chat.id, "📋 Это всё твоё расписание на неделю!")


@bot.message_handler(func=lambda m: m.text == "Создать свое расписание✨")
def create_schedule(message):
    print(f"🔥 CREATE SCHEDULE: {message.from_user.id}")
    markup = InlineKeyboardMarkup(row_width=1)
    for day_name in days_list:
        emoji = day_emojis[day_name]
        markup.add(InlineKeyboardButton(f"{day_name}{emoji}", callback_data=f"day_{day_name}"))
    bot.send_message(message.chat.id, "Отлично! С какого дня начнем? 😊", reply_markup=markup)


@bot.message_handler(func=lambda m: m.text == "💼Расписание на сегодня")
def today_schedule(message):
    user_id = message.from_user.id
    day_name = days[get_tomsk_time().isoweekday()]
    lessons, extras = get_user_schedule(user_id)
    text = f"📚Расписание на <b>{day_name}</b>:\n\n"
    if day_name in lessons and lessons[day_name]:
        for i, lesson in enumerate(lessons[day_name], 1): text += f"{i}. <b>{lesson}</b>\n"
    else:
        text += "❌ Расписания на этот день нету\n"
    if day_name in extras and extras[day_name]:
        text += "\n🕶 <b>Доп. занятия:</b>\n"
        for extra in extras[day_name]: text += f"• <i>{extra['name']} {extra['time']}</i>\n"

    notes_today = [n for n in notes.values() if n.get('schedule_day') == day_name]
    if notes_today:
        text += "\n\n📝 <b>Твои заметки:</b>\n" + "\n".join([f"• {n['text']}" for n in notes_today])

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📝 Добавить заметку", callback_data="add_note"))
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='HTML')


@bot.message_handler(func=lambda m: m.text == "🕓Расписание на завтра")
def tomorrow_schedule(message):
    user_id = message.from_user.id
    tomorrow = (get_tomsk_time().date() + datetime.timedelta(days=1)).isoweekday()
    day_name = days[tomorrow]
    lessons, extras = get_user_schedule(user_id)
    text = f"📚Расписание на <b>{day_name}</b>:\n\n"
    if day_name in lessons and lessons[day_name]:
        for i, lesson in enumerate(lessons[day_name], 1): text += f"{i}. <b>{lesson}</b>\n"
    else:
        text += "❌ Расписания на этот день нету\n"
    if day_name in extras and extras[day_name]:
        text += "\n🕶 <b>Доп. занятия:</b>\n"
        for extra in extras[day_name]: text += f"• <i>{extra['name']} {extra['time']}</i>\n"

    notes_for_day = [n for n in notes.values() if n.get('schedule_day') == day_name]
    if notes_for_day:
        text += "\n\n📝 Ваши заметки:\n"
        for note in notes_for_day:
            text += f"• {note['text']}\n"

    bot.send_message(message.chat.id, text, parse_mode='HTML')


@bot.message_handler(func=lambda m: m.text == "📆Расписание на число--")
def date_schedule(message):
    user_states[message.from_user.id] = {"step": "await_schedule_date"}
    bot.send_message(message.chat.id, "📅 На какое число вы хотите узнать расписание? Введите дату в формате дд.мм:")


# CALLBACK ОБРАБОТЧИКИ
@bot.callback_query_handler(func=lambda call: call.data.startswith("day_"))
def day_selected(call):
    user_id = call.from_user.id
    day = call.data.replace("day_", "")
    current_day_states[user_id] = day

    if day == "Воскресенье":
        markup = InlineKeyboardMarkup().add(
            InlineKeyboardButton("🕶 Добавить доп занятие", callback_data="add_extra_now"))
        bot.edit_message_text(f"⛪ {day} - выходной!\n\nХочешь добавить доп. занятия?",
                              call.message.chat.id, call.message.message_id, reply_markup=markup)
    else:
        user_states[user_id] = {"step": "ask_lessons_count", "current_day": day}
        bot.edit_message_text(f"✅ {day}\n📊 Сколько уроков? (1-8)", call.message.chat.id, call.message.message_id)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("edit_"))
def edit_day(call):
    user_id = call.from_user.id
    day = call.data.replace("edit_", "")
    user_states[user_id] = {"step": "ask_lessons_count", "current_day": day, "edit_mode": True}
    current_day_states[user_id] = day
    bot.edit_message_text(f"✏️ <b>Редактирование {day}</b>\n📊 Сколько уроков? (1-8)",
                          call.message.chat.id, call.message.message_id)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data == "add_extra_now")
def add_extra_now(call):
    user_id = call.from_user.id
    if user_id not in current_day_states:
        bot.answer_callback_query(call.id, "Сначала выбери день!")
        return
    day = current_day_states[user_id]
    user_states[user_id] = {"step": "extra_time", "current_day": day}
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "🕐 Время занятия? (17:00)")


@bot.callback_query_handler(func=lambda call: call.data == "next_days")
def next_days(call):
    user_id = call.from_user.id
    markup = get_remaining_days_buttons(user_id)
    bot.edit_message_text("Отлично! Что дальше?", call.message.chat.id, call.message.message_id, reply_markup=markup)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data == "schedule_done")
def finish_schedule(call):
    user_id = call.from_user.id
    save_user_schedules()
    bot.delete_message(call.message.chat.id, call.message.message_id)

    # Проверяем есть ли у пользователя расписание (оно уже есть, раз завершился ввод)
    if user_id in user_schedules and user_schedules[user_id].get('lessons'):
        # Убираем кнопку "Создать свое расписание✨"
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
        markup.row(KeyboardButton("📅 Расписание на неделю"))
        markup.row(KeyboardButton("📆Расписание на число--"), KeyboardButton("🕓Расписание на завтра"))
        markup.row(KeyboardButton("💼Расписание на сегодня"))
    else:
        # На случай, если расписание вдруг нет, показать только создать
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(KeyboardButton("Создать свое расписание✨"))

    bot.send_message(call.message.chat.id,
                     "🎉🎉🎉 <b>Расписание готово!</b> 😎✨\n\nТеперь используй кнопки ниже!",
                     reply_markup=markup, parse_mode='Markdown')
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data == "finish_edit")
def finish_edit(call):
    bot.delete_message(call.message.chat.id, call.message.message_id)
    bot.send_message(call.message.chat.id, "✅ Расписание обновлено!")
    bot.answer_callback_query(call.id)


# СИСТЕМА ЗАМЕТОК
@bot.callback_query_handler(
    func=lambda call: call.data in ["add_note", "time_select", "tomorrow", "tomorrow_cb", "other_date_cb"])
def callback_handler(call):
    user_id = call.from_user.id

    if call.data == "add_note":
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(InlineKeyboardButton("🕐 С временем", callback_data="time_select"),
                   InlineKeyboardButton("📅 Завтра", callback_data="tomorrow"))
        bot.edit_message_text("Выбери тип заметки:", call.message.chat.id, call.message.message_id, reply_markup=markup)

    elif call.data == "time_select":
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(InlineKeyboardButton("📅 Завтра", callback_data="tomorrow_cb"),
                   InlineKeyboardButton("📆 Другая дата", callback_data="other_date_cb"))
        bot.edit_message_text("Выбери дату:", call.message.chat.id, call.message.message_id, reply_markup=markup)

    elif call.data == "tomorrow" or call.data == "tomorrow_cb":
        user_states[user_id] = {"step": "tomorrow_time"}
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.send_message(call.message.chat.id, "📝 Введи время (17:00):")

    elif call.data == "other_date_cb":
        user_states[user_id] = {"step": "other_date"}
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.send_message(call.message.chat.id, "📅 Введи дату (04.12):")

    bot.answer_callback_query(call.id)


# ГЛАВНЫЙ ОБРАБОТЧИК СОСТОЯНИЙ
@bot.message_handler(func=lambda message: True)
def handle_states(message):
    user_id = message.from_user.id
    if user_id not in user_states: return

    state = user_states[user_id]
    step = state.get("step")

    # ЗАМЕТКИ
    if step == "tomorrow_time":
        time_input = message.text.strip()
        if len(time_input) == 5 and time_input[2] == ':':
            state["time"] = time_input
            state["step"] = "tomorrow_note"
            bot.send_message(message.chat.id, f"Хорошо, что хочешь добавить в свой план на завтра в {time_input}?")
        else:
            bot.send_message(message.chat.id, "❌ Время: ЧЧ:ММ (17:00)")
        return

    elif step == "other_date":
        date_input = message.text.strip()
        try:
            current_year = get_tomsk_time().year
            target_date = datetime.datetime.strptime(f"{current_year}.{date_input}", "%Y.%d.%m").date()
            if target_date > get_tomsk_time().date() + datetime.timedelta(days=7):
                bot.send_message(message.chat.id, "❌ Дата не дальше 7 дней!")
                return
            state["date"] = date_input
            state["step"] = "other_time"
            bot.send_message(message.chat.id, "✅ Хорошо, теперь введи время (17:00):")
        except:
            bot.send_message(message.chat.id, "❌ Дата: дд.мм (04.12)")
        return

    elif step == "other_time":
        time_input = message.text.strip()
        if len(time_input) == 5 and time_input[2] == ':':
            state["time"] = time_input
            state["step"] = "other_note"
            bot.send_message(message.chat.id, f"Хорошо, что хочешь добавить на {state['date']} в {time_input}?")
        else:
            bot.send_message(message.chat.id, "❌ Время: ЧЧ:ММ (17:00)")
        return

    elif step == "tomorrow_note" or step == "other_note":
        note_text = message.text
        if step == "tomorrow_note":
            note_id = f"tom_{int(time.time())}"
            tomorrow = get_tomsk_time().date() + datetime.timedelta(days=1)
            time_obj = datetime.datetime.strptime(state["time"], "%H:%M").time()
            notes[note_id] = {
                "text": note_text,
                "reminder_time": datetime.datetime.combine(tomorrow, time_obj, tzinfo=TOMSK_TZ).isoformat(),
                "schedule_day": days[tomorrow.isoweekday()],
                "user_id": user_id
            }
            save_notes()
            bot.send_message(message.chat.id, "✅ Ваш план на завтра успешно отредактирован!")
        else:
            note_id = f"other_{state['date']}_{state['time'].replace(':', '')}"
            current_year = get_tomsk_time().year
            target_date = datetime.datetime.strptime(f"{current_year}.{state['date']}", "%Y.%d.%m").date()
            time_obj = datetime.datetime.strptime(state["time"], "%H:%M").time()
            notes[note_id] = {
                "text": note_text,
                "reminder_time": datetime.datetime.combine(target_date, time_obj, tzinfo=TOMSK_TZ).isoformat(),
                "schedule_day": state['date'],
                "user_id": user_id
            }
            save_notes()
            bot.send_message(message.chat.id, f"✅ Ваш план на {state['date']} успешно отредактирован!")
        del user_states[user_id]
        return

    # УРОКИ
    if step == "ask_lessons_count":
        try:
            count = int(message.text.strip())
            if 1 <= count <= 8:
                day = state['current_day']
                if user_id not in user_schedules:
                    user_schedules[user_id] = {'lessons': {}, 'extra_lessons': {}}
                # 🔥 ПЕРЕЗАПИСЬ ДЛЯ РЕДАКТИРОВАНИЯ
                if 'edit_mode' in state:
                    user_schedules[user_id]['lessons'][day] = []
                elif day not in user_schedules[user_id]['lessons']:
                    user_schedules[user_id]['lessons'][day] = []
                user_states[user_id] = {
                    "step": "collect_lessons",
                    "current_day": day,
                    "lesson_num": 1,
                    "total_lessons": count
                }
                bot.send_message(message.chat.id, f"📚 Введи {count} уроков:\n\n1 урок:")
            else:
                bot.send_message(message.chat.id, "❌ Введите число от 1 до 8!")
        except:
            bot.send_message(message.chat.id, "❌ Введите число от 1 до 8!")
        return

    elif step == "collect_lessons":
        day = state['current_day']
        user_schedules[user_id]['lessons'][day].append(message.text.strip())
        if state['lesson_num'] < state['total_lessons']:
            state['lesson_num'] += 1
            bot.send_message(message.chat.id, f"{state['lesson_num']} урок:")
        else:
            save_user_schedules()
            current_day_states[user_id] = day
            # 🔥 ТОЛЬКО ДВЕ КНОПКИ ПОСЛЕ УРОКОВ!
            markup = InlineKeyboardMarkup()
            markup.row(
                InlineKeyboardButton("🕶 Добавить доп занятие", callback_data="add_extra_now"),
                InlineKeyboardButton("➡️ Перейти к остальным дням", callback_data="next_days")
            )
            bot.send_message(message.chat.id, "✅ Уроки добавлены!", reply_markup=markup)
        return

    elif step == "extra_time":
        time_str = message.text.strip()
        if len(time_str) == 5 and time_str[2] == ':':
            state["extra_time"] = time_str
            state["step"] = "extra_name"
            bot.send_message(message.chat.id, "Название занятия?😇")
        else:
            bot.send_message(message.chat.id, "❌ Формат времени: ЧЧ:ММ")
        return

    elif step == "extra_name":
        day = state['current_day']
        if day not in user_schedules[user_id].setdefault('extra_lessons', {}):
            user_schedules[user_id]['extra_lessons'][day] = []
        user_schedules[user_id]['extra_lessons'][day].append({
            "time": state["extra_time"],
            "name": message.text.strip()
        })
        save_user_schedules()
        current_day_states[user_id] = day
        markup = InlineKeyboardMarkup()
        markup.row(
            InlineKeyboardButton("🕶 Добавить ещё", callback_data="add_extra_now"),
            InlineKeyboardButton("➡️ Перейти к остальным дням", callback_data="next_days")
        )
        bot.send_message(message.chat.id, f"✅Занятие '{message.text.strip()}' в {state['extra_time']} добавлено!")
        bot.send_message(message.chat.id, "Что дальше?)", reply_markup=markup)
        del user_states[user_id]
        return

    elif step == "await_schedule_date":
        date_text = message.text.strip()
        try:
            current_year = get_tomsk_time().year
            date_obj = datetime.datetime.strptime(f"{current_year}.{date_text}", "%Y.%d.%m").date()
            day_name = days[date_obj.isoweekday()]
            lessons, extras = get_user_schedule(user_id)
            text = f"📚Расписание на <b>{day_name}</b> ({date_text}):\n\n"
            if day_name in lessons and lessons[day_name]:
                for i, lesson in enumerate(lessons[day_name], 1):
                    text += f"{i}. <b>{lesson}</b>\n"
            else:
                text += "❌ Расписания на этот день нету\n"
            if day_name in extras and extras[day_name]:
                text += "\n🕶 <b>Доп. занятия:</b>\n"
                for extra in extras[day_name]:
                    text += f"• <i>{extra['name']} {extra['time']}</i>\n"
            bot.send_message(message.chat.id, text, parse_mode='HTML')
        except:
            bot.send_message(message.chat.id, "❌ Формат: дд.мм (04.12)")
        del user_states[user_id]


if __name__ == "__main__":
    print("🚀 Бот запущен!")
    while True:
        try:
            bot.polling(none_stop=True, interval=1)
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            time.sleep(5)
