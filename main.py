# -*- coding: utf-8 -*-
# ============================================================
#  КАРМАННЫЙ ТОВАРИЩ — чат-интерфейс (Kivy) v0.3
#  v0.3: чиню voice (mActivity вместо mCurrentActivity, ошибки по шагам),
#    клавиатура больше не закрывает поле ввода (soft_input_mode=resize),
#    команда «чур ...» — голосовой клич, worker снова метод класса.
#  Файлы проекта: main.py (этот) + bot_core.py (логика бота v0.11)
#  Сборка: buildozer.spec + .github/workflows/build.yml → APK
# ============================================================
import os, re, json, threading
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.graphics import Color, RoundedRectangle

Window.soft_input_mode = "resize"   # клавиатура сжимает окно — поле ввода всегда видно

import bot_core

BG = (0.078, 0.102, 0.133, 1)      # фон: тёмно-синий
PANEL = (0.11, 0.145, 0.188, 1)    # шапка и панель ввода
ME = (0.23, 0.48, 0.84, 1)         # пузырь моих сообщений
BOT = (0.17, 0.21, 0.26, 1)        # пузырь бота
TEXT = (0.91, 0.93, 0.96, 1)
MUTED = (0.62, 0.68, 0.76, 1)
ACCENT = (0.45, 0.68, 0.95, 1)     # курсор ввода (светло-голубой)

# Kivy не рисует цветные эмодзи — убираем их из ответов, чтобы не были квадратами
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF"
    "\u2b50\u2b55\u274c\u2705\u26d4\u2049\u203c\u3030\u303d\u3297\u3299\ufe0f\u200d]"
)


def strip_emoji(s):
    s = EMOJI_RE.sub("", s)
    return re.sub(r" {2,}", " ", s).strip()


def rounded(widget, color, radius=12):
    """Просто фон со скруглением для любого виджета."""
    with widget.canvas.before:
        Color(*color)
        widget._bg = RoundedRectangle(radius=[dp(radius)], pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda i, v: setattr(widget._bg, "pos", v),
                size=lambda i, v: setattr(widget._bg, "size", v))


class Bubble(Label):
    def __init__(self, text, mine=False, system=False, **kw):
        super().__init__(**kw)
        self.mine, self.system = mine, system
        self.markup = False
        self.halign = "center" if system else ("right" if mine else "left")
        self.valign = "middle"
        self.size_hint_y = None
        self.padding = [dp(12), dp(9)]
        self.font_size = sp(15)
        self.color = MUTED if system else TEXT
        self.text = strip_emoji(text)
        self._bg_color = MUTED[:3] + (0.14,) if system else (ME if mine else BOT)
        rounded(self, self._bg_color, radius=16)
        self.bind(texture_size=self._upd_h, width=self._upd_tw)
        self._upd_h()

    def _upd_tw(self, *a):
        self.text_size = (self.width - dp(24), None)

    def _upd_h(self, *a):
        self.height = max(dp(42), self.texture_size[1] + dp(18))


class ChatApp(App):
    title = "Карманный Товарищ"

    def build(self):
        Window.clearcolor = BG
        self.mem = bot_core.load_mem()
        self.state = {"riddle": None, "custom_rules": [], "custom_answers": {},
                      "dict_words": {},
                      "ask_name": self.mem["name"] is None and self.mem["meetings"] == 0}
        try:
            with open(bot_core.DICT_SAVE, "r", encoding="utf-8") as f:
                bot_core.apply_dict(self.state, json.load(f))
        except Exception:
            pass

        self._recognizer = None   # системный распознаватель речи
        self.restored = False   # восстановление с GitHub делаем в after_start, чтобы не тормозить запуск
        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        # --- шапка ---
        head = BoxLayout(size_hint_y=None, height=dp(48), padding=[dp(12), 0], spacing=dp(8))
        rounded(head, PANEL)
        head.add_widget(Label(text="Карманный Товарищ", bold=True, font_size=sp(17),
                              color=TEXT, size_hint_x=1))
        self.net_label = Label(text="…", font_size=sp(13), color=MUTED, size_hint_x=None,
                               width=dp(90), halign="right")
        self.net_label.bind(size=lambda i, s: setattr(i, "text_size", s))
        head.add_widget(self.net_label)
        root.add_widget(head)

        # --- лента сообщений ---
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(2))
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(8), padding=[dp(2), dp(6)])
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        root.add_widget(self.scroll)

        # --- панель ввода ---
        bar = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(8))
        rounded(bar, PANEL)
        self.inp = TextInput(multiline=False, hint_text="Напиши что-нибудь…",
                             font_size=sp(15), foreground_color=TEXT,
                             background_color=BG, cursor_color=ACCENT,
                             padding=[dp(14), dp(14), dp(10), dp(14)])
        self.inp.bind(on_text_validate=self.send)
        bar.add_widget(self.inp)
        mic = Button(text="Говори", font_size=sp(12), bold=True, size_hint_x=None, width=dp(70),
                     background_normal="", background_down="",
                     background_color=ACCENT, color=TEXT)
        mic.bind(on_press=self.start_voice)
        bar.add_widget(mic)
        btn = Button(text="OK", font_size=sp(16), bold=True, size_hint_x=None, width=dp(64),
                     background_normal="", background_down="",
                     background_color=ME, color=TEXT)
        btn.bind(on_press=self.send)
        bar.add_widget(btn)
        root.add_widget(bar)

        # --- старт: приветствие и сторож сети ---
        self.watcher = bot_core.NetWatcher(interval=20, notify=self.on_net_event)
        self.state["watcher"] = self.watcher
        self.watcher.start()
        Clock.schedule_interval(self.tick_status, 5)
        Clock.schedule_interval(self.check_reminders, 20)
        Clock.schedule_once(lambda dt: self.add_bubble(bot_core.greet(self.mem)), 0.1)
        Clock.schedule_once(self.after_start, 0.8)
        return root

    def after_start(self, dt):
        """Авто-восстановление памяти с GitHub, затем запрос разрешений."""
        if not self.restored and self.mem.get("meetings", 0) == 0 and not self.mem.get("facts"):
            try:
                content = bot_core.read_backup()
                if content:
                    d = json.loads(content)
                    with open(bot_core.SAVE, "w", encoding="utf-8") as f:
                        json.dump(d, f, ensure_ascii=False, indent=1)
                    self.mem.update(d)
                    self.restored = True
            except Exception:
                pass
        if self.restored:
            self.add_bubble(
                f"Нашёл свой бэкап на GitHub и вспомнил всё: фактов "
                f"{len(self.mem.get('facts', []))}, дней {len(self.mem.get('days', []))}.",
                system=True)
        try:
            from android.permissions import request_permissions, Permission
            request_permissions([Permission.RECORD_AUDIO,
                                 Permission.CAMERA,
                                 Permission.POST_NOTIFICATIONS])
        except Exception:
            pass

    # ---------- сообщения ----------

    def add_bubble(self, text, mine=False, system=False):
        b = Bubble(text, mine=mine, system=system)
        row = BoxLayout(size_hint_y=None, height=b.height, spacing=dp(4))
        if system:
            row.add_widget(b)
        elif mine:
            row.add_widget(Widget(size_hint_x=0.2))
            row.add_widget(b)
        else:
            row.add_widget(b)
            row.add_widget(Widget(size_hint_x=0.2))
        b.bind(height=row.setter("height"))
        self.grid.add_widget(row)
        Clock.schedule_once(self.scroll_end, 0.05)
    def scroll_end(self, *a):
        self.scroll.scroll_y = 0

    def add_image(self, url):
        """Картинка в чате: подгружается по сети, при ошибке тихо пропускается."""
        try:
            from kivy.uix.image import AsyncImage
            img = AsyncImage(source=url, size_hint_y=None, height=dp(190),
                             allow_stretch=True, keep_ratio=True)
            row = BoxLayout(size_hint_y=None, height=dp(190), padding=[dp(10), 0])
            row.add_widget(img)
            row.add_widget(Widget(size_hint_x=0.2))
            self.grid.add_widget(row)
            Clock.schedule_once(self.scroll_end, 0.05)
        except Exception:
            pass

    def on_net_event(self, kind, t):
        msg = bot_core.NET_UP if kind == "up" else bot_core.NET_DOWN
        line = strip_emoji(__import__("random").choice(msg).format(t=t))
        Clock.schedule_once(lambda dt: self.add_bubble(line, system=True), 0)
        self.tick_status(0)

    def tick_status(self, dt):
        s = self.state["watcher"].state if self.state.get("watcher") else None
        self.net_label.text = "…" if s is None else ("сеть есть" if s else "офлайн")

    def start_voice(self, *a):
        """Голосовой ввод: системный SpeechRecognizer -> текст в поле ввода.
        Каждый шаг в своём try — по сообщению видно, на чём споткнулось."""
        self.speak_bubble("Голос: стартую распознавание…")
        try:
            from jnius import autoclass, PythonJavaClass, java_method
        except Exception as e:
            self.speak_bubble("Голос: нет pyjnius — " + type(e).__name__ + ": " + str(e))
            return
        try:
            PA = autoclass("org.kivy.android.PythonActivity")
        except Exception as e:
            self.speak_bubble("Голос: активити — " + type(e).__name__ + ": " + str(e))
            return
        try:
            act = getattr(PA, "mCurrentActivity", None) or getattr(PA, "mActivity", None)
        except Exception:
            act = None
        if act is None:
            self.speak_bubble("Голос: активити ещё не готово — нажми «Говори» ещё раз.")
            return
        try:
            SR = autoclass("android.speech.SpeechRecognizer")
            RI = autoclass("android.speech.RecognizerIntent")
            Intent = autoclass("android.content.Intent")
        except Exception as e:
            self.speak_bubble("Голос: классы речи — " + type(e).__name__ + ": " + str(e))
            return
        try:
            ok = SR.isRecognitionAvailable(act)
        except Exception as e:
            ok = None  # не удалось спросить — пробуем всё равно
        if ok is False:
            self.speak_bubble("На телефоне нет распознавания речи.\n"
                              "Поставь из Play Маркета «Speech Services by Google»\n"
                              "(или «Голосовой ввод Google») и разреши микрофон.")
            return
        try:
            if self._recognizer is not None:
                self._recognizer.destroy()
        except Exception:
            pass
        self._recognizer = None

        friend = self
        if not hasattr(self, "_voice_listener") or self._voice_listener is None:
            class Listener(PythonJavaClass):
                __javainterfaces__ = ["android/speech/RecognitionListener"]
                __javacontext__ = "self"

                @java_method("()V")
                def onReadyForSpeech(self):
                    pass
                @java_method("()V")
                def onBeginningOfSpeech(self):
                    friend.speak_bubble("Слушаю…")
                @java_method("()V")
                def onEndOfSpeech(self):
                    pass
                @java_method("(F)V")
                def onRmsChanged(self, rmsdB):
                    pass
                @java_method("([B)V")
                def onBufferReceived(self, buffer):
                    pass
                @java_method("(I)V")
                def onError(self, err):
                    msgs = {6: "Тишина — не услышал тебя",
                            7: "Не разобрал, повтори ещё раз",
                            8: "Голосовой сервис недоступен (Speech Services by Google выключен?)",
                            9: "Нет доступа к микрофону — разреши микрофон для приложения"}
                    friend.speak_bubble(msgs.get(err, "Ошибка распознавания, код " + str(err)))
                @java_method("(Landroid/os/Bundle;)V")
                def onPartialResults(self, partialResults):
                    pass
                @java_method("(Landroid/os/Bundle;)V")
                def onResults(self, results):
                    text = ""
                    try:
                        arr = results.getStringArrayList(SR.RESULTS_RECOGNITION)
                        if arr is not None and arr.size() > 0:
                            text = str(arr.get(0))
                    except Exception:
                        pass
                    if text:
                        Clock.schedule_once(lambda dt: friend._voice_result(text), 0)
                    else:
                        friend.speak_bubble("Не услышал ни слова. Попробуй ещё раз или напиши текстом.")
                @java_method("(ILandroid/os/Bundle;)V")
                def onEvent(self, eventType, params):
                    pass
            self._voice_listener = Listener()

        try:
            intent = Intent(RI.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RI.EXTRA_LANGUAGE_MODEL, RI.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RI.EXTRA_LANGUAGE, "ru")
            intent.putExtra(RI.EXTRA_MAX_RESULTS, 3)
        except Exception as e:
            self.speak_bubble("Голос: интент — " + type(e).__name__ + ": " + str(e))
            return
        try:
            intent.putExtra(RI.EXTRA_PREFER_OFFLINE, True)
        except Exception:
            pass  # поле есть не на всех версиях Android — не критично
        try:
            sr = SR.createSpeechRecognizer(act)
            sr.setRecognitionListener(self._voice_listener)
            sr.startListening(intent)
            self._recognizer = sr
        except Exception as e:
            self.speak_bubble("Голос: запуск — " + type(e).__name__ + ": " + str(e))

    def _voice_result(self, text):
        self.inp.text = text
        self.inp.focus = True
        self.speak_bubble("Услышал: «" + text + "» — поправь или жми ОК.")

    def speak_bubble(self, text):
        Clock.schedule_once(lambda dt: self.add_bubble(text, system=True), 0)

    def check_reminders(self, dt):
        """Раз в 20 сек проверяем напоминания: сообщение в чат + системное уведомление."""
        try:
            fired = bot_core.due_reminders(self.mem)
            fired += bot_core.due_tasks(self.mem)
        except Exception:
            return
        for t in fired:
            self.add_bubble(t, system=True)
            bot_core.android_notify("Карманный Товарищ", t)
            bot_core.save_mem(self.mem)

    def send(self, *a):
        text = self.inp.text.strip()
        if not text:
            return
        self.inp.text = ""
        self.inp.focus = True
        self.add_bubble(text, mine=True)
        threading.Thread(target=self.worker, args=(text,), daemon=True).start()

    def worker(self, text):
        # «чур привет» / «чур найди кот» -> голосовой клич: снимаем «чур» в начале
        text = re.sub(r"^\s*ч[уу]р\b[,:]?!*\s*", "", text, flags=re.IGNORECASE)
        reply = bot_core.handle_message(text, self.mem, self.state)
        # картинки из ответа бота: [IMG:ссылка] -> показываем в чате
        imgs = re.findall(r"\[IMG:(\S+?)\]", reply)
        if imgs:
            reply = re.sub(r"\s*\[IMG:\S+?\]", "", reply).strip()
        # знакомство с именем (как в консольной версии)
        if self.state.get("ask_name") and not any(re.search(p, text.lower()) for p, _ in bot_core.RULES):
            words = re.findall(r"[а-яёa-z\-]{2,}", text.lower())
            if 1 <= len(words) <= 2:
                self.mem["name"] = words[0].capitalize()
                self.state["ask_name"] = False
                bot_core.save_mem(self.mem)
                reply = f"Приятно, {self.mem['name']}! Запомнил на века. Скажи «помощь» — узнаешь мои умения."
            else:
                reply += "\nА между делом — как тебя зовут?"
                bot_core.save_mem(self.mem)
        Clock.schedule_once(lambda dt: self.add_bubble(reply), 0)
        for u in imgs:
            Clock.schedule_once(lambda dt, url=u: self.add_image(url), 0.15)

    def on_stop(self):
        try:
            self.watcher.stop()
        except Exception:
            pass
        try:
            if self._recognizer is not None:
                self._recognizer.destroy()
        except Exception:
            pass
        self.mem["meetings"] += 1
        from datetime import datetime
        self.mem["last_seen"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        bot_core.save_mem(self.mem)


def _crash_screen(err):
    """Экран ошибки вместо молчаливого вылета: показывает traceback."""
    Window.clearcolor = (0.18, 0.03, 0.03, 1)
    root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
    root.add_widget(Label(text="Упс, ошибка! Пришлите этот текст Алисе:", bold=True,
                          font_size=sp(15), color=(1, 0.85, 0.85, 1),
                          size_hint_y=None, height=dp(36)))
    scr = ScrollView()
    lbl = Label(text=err, font_size=sp(10), color=(1, 0.92, 0.92, 1), halign="left",
                valign="top", size_hint_y=None, padding=[dp(8)] * 2)
    lbl.bind(width=lambda i, s: setattr(i, "text_size", (s, None)))
    lbl.bind(texture_size=lambda i, s: setattr(i, "height", s[1]))
    scr.add_widget(lbl)
    root.add_widget(scr)
    Window.add_widget(root)


if __name__ == "__main__":
    import time, traceback
    try:
        ChatApp().run()
    except Exception:
        err = traceback.format_exc()
        # копия ошибки в файл (чёрный ящик)
        try:
            from datetime import datetime
            with open(os.path.join(bot_core.DATA_DIR, "crash_log.txt"), "a", encoding="utf-8") as f:
                f.write("\n=== " + datetime.now().strftime("%d.%m.%Y %H:%M:%S") + " ===\n" + err)
        except Exception:
            pass
        # показать ошибку на экране и не закрывать приложение молча
        try:
            _crash_screen(err)
            while True:
                time.sleep(1)
        except Exception:
            pass
