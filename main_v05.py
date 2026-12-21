# -*- coding: utf-8 -*-
# ============================================================
#  КАРМАННЫЙ ТОВАРИЩ — чат-интерфейс (Kivy) v0.5
#  v0.5: ИСПРАВЛЕНО ЗАВИСАНИЕ ПРИ ЗАПУСКЕ: восстановление памяти с GitHub
#        больше не тормозит интерфейс (сетевые дела ушли в фоновый поток);
#        новый вид: градиентный фон, аватар, статус сети, плавные пузыри,
#        «Товарищ думает…» с бегущими точками, быстрые кнопки-чипсы;
#        механика поиска видна: бот показывает шаги («Ищу в Википедии…»,
#        «Читаю статью…», «Сохраняю в журнал…») — их отдаёт bot_core v0.14;
#        голос: если нет разрешения на микрофон — дожидаемся ответа,
#        а не выключаемся навсегда (3 попытки).
#  v0.4: голос с горячим словом «чур» (слушает постоянно, как «Ок, Гугл»:
#        «чур» — бот слушает команду следующие 12 секунд; «чур план» — сразу),
#        клавиатура больше не закрывает поле ввода (resize + резервная
#        авто-подстройка), кнопка ОК и отправка работают.
#  Файлы проекта: main.py (этот) + bot_core.py (логика бота v0.14)
#  Сборка: buildozer.spec + .github/workflows/build.yml → APK
# ============================================================
import os, re, json, time, threading
from datetime import datetime
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse
from kivy.graphics.texture import Texture

Window.soft_input_mode = "resize"   # клавиатура ужимает окно; ниже есть и резервная подстройка

import bot_core

# --- палитра: тёмный вечерний градиент + синие/янтарные акценты ---
BG_TOP = (0.055, 0.055, 0.106, 1)      # верх фона
BG_BOT = (0.098, 0.078, 0.165, 1)      # низ фона (чуть сиреневее)
PANEL = (0.098, 0.106, 0.176, 0.96)    # шапка и панель ввода (полупрозрачные)
ME = (0.208, 0.439, 0.949, 1)          # пузырь моих сообщений: живой синий
BOT = (0.125, 0.137, 0.208, 1)         # пузырь бота: графитовый
BOT_BORDER = (1.0, 1.0, 1.0, 0.07)
STEP_BG = (0.157, 0.169, 0.250, 0.85)  # пузырёк-шаг: серый камешек
TEXT = (0.933, 0.945, 0.980, 1)
MUTED = (0.62, 0.66, 0.74, 1)
ACCENT = (1.0, 0.76, 0.28, 1)          # янтарный: микрофон/подсветка
GOOD = (0.30, 0.80, 0.49, 1)
BAD = (0.85, 0.30, 0.30, 1)

# Kivy не рисует цветные эмодзи — убираем их из текстов, чтобы не были квадратами
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF"
    "\u2b50\u2b55\u274c\u2705\u26d4\u2049\u203c\u3030\u303d\u3297\u3299\ufe0f\u200d]")


def strip_emoji(s):
    s = EMOJI_RE.sub("", s)
    return re.sub(r" {2,}", " ", s).strip()


def rounded(widget, color, radius=12, border=None):
    """Фон со скруглением для любого виджета (+ тонкая рамка, если просили)."""
    with widget.canvas.before:
        Color(*color)
        widget._bg = RoundedRectangle(radius=[dp(radius)], pos=widget.pos, size=widget.size)
        if border:
            Color(*border)
            widget._bline = Line(rounded_rectangle=(
                widget.x, widget.y, widget.width, widget.height, dp(radius)), width=1)

    def _upd(i, v):
        widget._bg.pos = widget.pos
        widget._bg.size = widget.size
        if border:
            widget._bline.rounded_rectangle = (
                widget.x, widget.y, widget.width, widget.height, dp(radius))
    widget.bind(pos=_upd, size=_upd)


def gradient_texture(c1, c2, h=256):
    """Вертикальный градиент как текстура 1x256 (для фона приложения)."""
    buf = bytearray()
    for i in range(h):
        t = i / (h - 1)
        for ch in range(3):
            buf.append(int(255 * (c1[ch] + (c2[ch] - c1[ch]) * t)))
        buf.append(255)
    tex = Texture.create(size=(1, h))
    tex.blit_data(bytes(buf))
    return tex


# ---------------- голос: горячее слово «чур» ----------------

WAKE_RE = re.compile(r"^\s*ч[уу]р\b[,.!?\s]*(.*)$", re.IGNORECASE)
WAKE_WINDOW = 12.0  # секунд после «чур», когда принимаем команду без повтора слова

PREFS = os.path.join(bot_core.DATA_DIR, "pocket_prefs.json")


def load_prefs():
    try:
        with open(PREFS, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_prefs(d):
    try:
        with open(PREFS, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def split_wake(text):
    """('cmd', 'текст') — после «чур»; ('wake', '') — только «чур»;
    (None, None) — слова «чур» не было. «Чурка» не срабатывает."""
    m = WAKE_RE.match((text or "").strip())
    if not m:
        return None, None
    cmd = m.group(1).strip().strip(",.!?— ")
    return ("cmd", cmd) if cmd else ("wake", "")


try:
    from jnius import autoclass, PythonJavaClass, java_method
    _JNIUS_OK = True
except Exception:
    _JNIUS_OK = False


if _JNIUS_OK:

    class VoiceListener(PythonJavaClass):
        __javainterfaces__ = ["android/speech/RecognitionListener"]

        def __init__(self, sink):
            super().__init__()
            self.sink = sink

        @java_method("(Landroid/os/Bundle;)V")
        def onReadyForSpeech(self, params):
            self.sink("ready", None)

        @java_method("()V")
        def onBeginningOfSpeech(self):
            self.sink("speech", None)

        @java_method("(F)V")
        def onRmsChanged(self, rms):
            pass

        @java_method("([B)V")
        def onBufferReceived(self, buf):
            pass

        @java_method("()V")
        def onEndOfSpeech(self):
            self.sink("end", None)

        @java_method("(I)V")
        def onError(self, err):
            self.sink("error", int(err))

        def _pick(self, bundle):
            arr = bundle.getStringArrayList(autoclass("android.speech.SpeechRecognizer").RESULTS_RECOGNITION)
            if arr is not None and arr.size() > 0:
                return str(arr.get(0))
            return ""

        @java_method("(Landroid/os/Bundle;)V")
        def onResults(self, results):
            self.sink("final", self._pick(results))

        @java_method("(Landroid/os/Bundle;)V")
        def onPartialResults(self, partial):
            self.sink("partial", self._pick(partial))

        @java_method("(ILandroid/os/Bundle;)V")
        def onEvent(self, etype, params):
            pass


class VoiceController:
    """Постоянное прослушивание: SpeechRecognizer перезапускается сам,
    wake-слово «чур» включает командное окно на 12 секунд."""
    ERR = {1: "нет сети, распознавание перезапущу", 2: "сбой голосового сервиса",
           3: "звук не записался", 4: "сервис не отвечает", 5: "сервис занят",
           6: "тишина", 7: "не разобрал речь",
           8: "голосовой сервис недоступен — нужен «голосовой ввод Google»",
           9: "нет доступа к микрофону — разреши микрофон приложению"}

    def __init__(self, app):
        self.app = app
        self.want_on = True
        self.ready = False
        self.reason = ""
        self.sr = None
        self.listener = None
        self.armed_until = 0.0
        self.fails = 0
        self.perm_fails = 0
        self.SRCls = self.RI = self.Intent = self.act = None
        if not _JNIUS_OK:
            self.reason = "пока работаю без телефона — пиши текстом"
            return
        try:
            PAc = autoclass("org.kivy.android.PythonActivity")
            self.act = getattr(PAc, "mCurrentActivity", None)
            if self.act is None:
                self.act = getattr(PAc, "mActivity", None)
        except Exception:
            self.act = None
        if self.act is None:
            self.reason = "активити не нашлось — перезапусти приложение"
            return
        try:
            self.SRCls = autoclass("android.speech.SpeechRecognizer")
            if not self.SRCls.isRecognitionAvailable(self.act):
                self.reason = "распознавание речи выключено в системе (голосовой ввод Google)"
                return
            self.RI = autoclass("android.speech.RecognizerIntent")
            self.Intent = autoclass("android.content.Intent")
            self.ready = True
        except Exception as e:
            self.reason = "не смог подготовить распознаватель: " + type(e).__name__

    def _make_intent(self):
        intent = self.Intent(self.RI.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(self.RI.EXTRA_LANGUAGE_MODEL, self.RI.LANGUAGE_MODEL_FREE_FORM)
        intent.putExtra(self.RI.EXTRA_LANGUAGE, "ru")
        intent.putExtra(self.RI.EXTRA_MAX_RESULTS, 3)
        for extra, val in (("EXTRA_PREFER_OFFLINE", True),
                           ("EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS", 8000),
                           ("EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS", 15000),
                           ("EXTRA_PARTIAL_RESULTS", True)):
            try:
                intent.putExtra(getattr(self.RI, extra), val)
            except Exception:
                pass
        return intent

    def start(self, silent=False):
        if not self.ready:
            if not silent:
                self.app.system_msg("Голос не заработал: " + self.reason)
            return
        if self.sr is None:
            self.sr = self.SRCls.createSpeechRecognizer(self.act)
            self.listener = VoiceListener(self.on_event)
            self.sr.setRecognitionListener(self.listener)
        try:
            self.sr.startListening(self._make_intent())
            self.fails = 0
            self.app.voice_state("listening")
            if not silent:
                self.app.system_msg("Голос включен: говори «чур» и команду. Например: «чур план».")
        except Exception as e:
            self.app.system_msg("Микрофон не запустился: " + type(e).__name__)

    def restart(self, delay=0.6):
        Clock.schedule_once(lambda dt: self._restart_now(), delay)

    def _restart_now(self):
        if not self.want_on:
            return
        try:
            if self.sr is not None:
                self.sr.destroy()
        except Exception:
            pass
        self.sr = None
        self.start(silent=True)

    def stop(self):
        self.want_on = False
        try:
            if self.sr is not None:
                self.sr.stopListening()
                self.sr.destroy()
        except Exception:
            pass
        self.sr = None
        self.app.voice_state("off")

    def toggle(self):
        if self.want_on:
            prefs = load_prefs()
            prefs["voice"] = False
            save_prefs(prefs)
            self.stop()
            self.app.system_msg("Голос выключен. Включить — кнопка «Голос: выкл» в шапке.")
        else:
            prefs = load_prefs()
            prefs["voice"] = True
            save_prefs(prefs)
            self.want_on = True
            self.start()

    def on_event(self, kind, payload):
        Clock.schedule_once(lambda dt: self._on_event(kind, payload), 0)

    def _on_event(self, kind, payload):
        if not self.want_on:
            return
        if kind == "ready":
            self.app.voice_state("listening")
        elif kind == "speech":
            self.app.voice_state("speech")
        elif kind == "partial":
            self._handle_text(payload, partial=True)
        elif kind == "final":
            self._handle_text(payload, partial=False)
            self.restart(0.4)
        elif kind == "error":
            code = payload
            if code in (1, 6, 7):      # сеть/тишина/не разобрал — обычное дело
                self.fails += 1
                self.restart(1.5 if self.fails >= 4 else 0.6)
            elif code == 5:            # сервис занят
                self.restart(0.6)
            elif code == 9:            # нет разрешения — ждём ответа диалога, потом пробуем снова
                self.perm_fails += 1
                if self.perm_fails >= 3:
                    self.want_on = False
                    self.app.voice_state("error")
                    self.app.system_msg("Голос остановлен: разреши микрофон приложению "
                                        "(настройки -> приложения -> Карманный Товарищ -> Разрешения), "
                                        "потом нажми «Голос: выкл».")
                else:
                    self.restart(5.0)
            elif code in (8, 2):       # нет сервиса — дальше без голоса
                self.want_on = False
                self.app.voice_state("error")
                self.app.system_msg("Голос остановлен: " + self.ERR.get(code, "сбой сервиса"))
            else:
                self.restart(1.0)

    def _handle_text(self, text, partial):
        if not text:
            return
        kind, cmd = split_wake(text)
        if kind is None:
            if not partial and self.armed_until > time.time():
                self.armed_until = 0.0
                self.app.voice_dispatch(text)
            return
        if kind == "wake":
            if self.armed_until < time.time() - 0.5:
                self.armed_until = time.time() + WAKE_WINDOW
                self.app.system_msg("Слушаю! Скажи команду, например: «план», «найди кота».")
            return
        if not partial and kind == "cmd":
            self.armed_until = 0.0
            self.app.voice_dispatch(cmd)


class Bubble(Label):
    """Пузырь сообщения. mine — моё (справа), system — служебное (по центру),
    step — статус-шаг «что я сейчас делаю» (по центру, поменьше)."""
    def __init__(self, text, mine=False, system=False, step=False, **kw):
        super().__init__(**kw)
        self.mine, self.system, self.step = mine, system, step
        self.markup = False
        self.halign = "center" if (system or step) else ("right" if mine else "left")
        self.valign = "middle"
        self.size_hint_y = None
        self.padding = [dp(14), dp(10)] if not (system or step) else [dp(12), dp(6)]
        self.font_size = sp(15) if not (system or step) else sp(12)
        self.color = MUTED if (system or step) else TEXT
        self.text = strip_emoji(text)
        if step:
            self._bg_color = STEP_BG
            rounded(self, self._bg_color, radius=12)
        else:
            self._bg_color = MUTED[:3] + (0.16,) if system else (ME if mine else BOT)
            if system:
                rounded(self, self._bg_color, radius=12)
            elif mine:
                rounded(self, self._bg_color, radius=20)
            else:
                rounded(self, self._bg_color, radius=20, border=BOT_BORDER)
        self.bind(texture_size=self._upd_h, width=self._upd_tw)
        self._upd_h()

    def _upd_tw(self, *a):
        self.text_size = (self.width - dp(28), None)

    def _upd_h(self, *a):
        self.height = max(dp(38 if self.step else 42), self.texture_size[1] + dp(20))


class ChatApp(App):
    title = "Карманный Товарищ"

    def build(self):
        Window.clearcolor = BG_TOP
        self.mem = bot_core.load_mem()
        self.state = {"riddle": None, "custom_rules": [], "custom_answers": {},
                      "dict_words": {},
                      "ask_name": self.mem["name"] is None and self.mem["meetings"] == 0}
        try:
            with open(bot_core.DICT_SAVE, "r", encoding="utf-8") as f:
                bot_core.apply_dict(self.state, json.load(f))
        except Exception:
            pass

        self.voice = VoiceController(self)
        self.restored = False
        self._h_pre = Window.height
        self._kbd_pad = 0
        self._typing = None
        self._typing_row = None
        self._typing_evt = None
        self._dotn = 0

        grad = gradient_texture(BG_TOP, BG_BOT)

        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        with root.canvas.before:
            Color(1, 1, 1, 1)
            self._bg_rect = Rectangle(texture=grad, pos=root.pos, size=root.size)
        root.bind(pos=lambda i, v: setattr(self._bg_rect, "pos", v),
                  size=lambda i, v: setattr(self._bg_rect, "size", v))

        # --- шапка: аватар, имя, статус сети, микрофон ---
        head = BoxLayout(size_hint_y=None, height=dp(58), padding=[dp(10), dp(8)], spacing=dp(10))
        rounded(head, PANEL, 18)
        av = Widget(size_hint=(None, None), size=(dp(36), dp(36)))
        with av.canvas.before:
            Color(*ME)
            self._av_ell = Ellipse(pos=av.pos, size=av.size)
        av.bind(pos=lambda i, v: setattr(self._av_ell, "pos", v),
                size=lambda i, v: setattr(self._av_ell, "size", v))
        av.add_widget(Label(text="К", bold=True, font_size=sp(17), color=(0.03, 0.05, 0.12, 1)))
        head.add_widget(av)
        col = BoxLayout(orientation="vertical", spacing=dp(1))
        name_lbl = Label(text="Карманный Товарищ", bold=True, font_size=sp(16),
                         color=TEXT, size_hint_y=None, height=dp(22), halign="left")
        name_lbl.bind(size=lambda i, s: setattr(i, "text_size", (s[0], None)))
        col.add_widget(name_lbl)
        self.net_label = Label(text="проверяю сеть…", font_size=sp(11), color=MUTED,
                               size_hint_y=None, height=dp(16), halign="left")
        self.net_label.bind(size=lambda i, s: setattr(i, "text_size", (s[0], None)))
        col.add_widget(self.net_label)
        head.add_widget(col)
        self.mic_btn = Button(text="Голос: вкл", font_size=sp(11), bold=True,
                              size_hint_x=None, width=dp(96),
                              background_normal="", background_down="",
                              background_color=GOOD, color=(0.04, 0.09, 0.06, 1))
        self.mic_btn.bind(on_press=lambda *a: self.voice.toggle())
        head.add_widget(self.mic_btn)
        root.add_widget(head)

        # --- лента сообщений ---
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(2),
                                 bar_color=(1, 1, 1, 0.15))
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(8), padding=[dp(2), dp(8)])
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        root.add_widget(self.scroll)

        # --- быстрые кнопки-чипсы ---
        chips_row = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(6))
        for label, action in (("помощь", "помощь"), ("план", "план"), ("как дела", "как дела"),
                              ("гугли:", "гугли: "), ("анекдот", "анекдот")):
            ch = Button(text=label, font_size=sp(12), background_normal="", background_down="",
                        background_color=PANEL, color=MUTED,
                        size_hint_x=None, width=dp(max(72, 14 * len(label) + 24)))
            if action.endswith(" "):
                ch.bind(on_press=lambda *a, act=action: self._fill_input(act))
            else:
                ch.bind(on_press=lambda *a, act=action: self.send_text(act))
            chips_row.add_widget(ch)
        root.add_widget(chips_row)

        # --- панель ввода: поле + кнопка отправки ---
        bar = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(8))
        rounded(bar, PANEL, 18)
        self.inp = TextInput(multiline=False, hint_text="Напиши или скажи «чур»…",
                             font_size=sp(15), foreground_color=TEXT,
                             background_color=(0, 0, 0, 0), cursor_color=ACCENT,
                             padding=[dp(14), dp(15), dp(10), dp(15)])
        self.inp.bind(on_text_validate=self.send, focus=self.on_focus)
        bar.add_widget(self.inp)
        btn = Button(text="Отправить", font_size=sp(13), bold=True, size_hint_x=None, width=dp(108),
                     background_normal="", background_down="",
                     background_color=ME, color=(0.04, 0.08, 0.18, 1))
        btn.bind(on_press=self.send)
        bar.add_widget(btn)
        root.add_widget(bar)

        # --- старт: приветствие, сторож сети, проверки ---
        self.watcher = bot_core.NetWatcher(interval=20, notify=self.on_net_event)
        self.state["watcher"] = self.watcher
        self.watcher.start()
        Clock.schedule_interval(self.tick_status, 5)
        Clock.schedule_interval(self.check_reminders, 20)
        Clock.schedule_once(lambda dt: self.add_bubble(bot_core.greet(self.mem)), 0.1)
        Clock.schedule_once(self.after_start, 0.8)
        return root

    def after_start(self, dt):
        """Только запуск фонового потока: интерфейс не ждём ни секунды."""
        threading.Thread(target=self._after_start_bg, daemon=True).start()

    def _after_start_bg(self):
        """Тяжёлое (сеть, разрешения) — в фоне, чтобы кнопки жили сразу."""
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
            self.system_msg(
                f"Нашёл свой бэкап на GitHub и вспомнил всё: фактов "
                f"{len(self.mem.get('facts', []))}, дней {len(self.mem.get('days', []))}.")
        try:
            from android.permissions import request_permissions, Permission
            request_permissions([Permission.RECORD_AUDIO,
                                 Permission.CAMERA,
                                 Permission.POST_NOTIFICATIONS])
        except Exception:
            pass
        # голос запускаем чуть позже, чтобы диалог разрешений успел показаться
        prefs = load_prefs()
        if self.voice.ready and prefs.get("voice", True):
            self.voice.want_on = True
            Clock.schedule_once(lambda dt: self.voice.start(silent=True), 3.0)
        elif self.voice.ready and not prefs.get("voice", True):
            self.voice.want_on = False
            Clock.schedule_once(lambda dt: self.voice_state("off"), 0)
        elif not self.voice.ready:
            Clock.schedule_once(
                lambda dt: self.system_msg("Голос пока не заработал: " + self.voice.reason +
                                           ". Напиши текстом — остальное всё умею."), 0.1)

    # ---------- сообщения ----------

    def add_bubble(self, text, mine=False, system=False, step=False):
        b = Bubble(text, mine=mine, system=system, step=step)
        row = BoxLayout(size_hint_y=None, height=b.height, spacing=dp(4))
        if system or step:
            row.add_widget(Widget(size_hint_x=0.15))
            row.add_widget(b)
            row.add_widget(Widget(size_hint_x=0.15))
        elif mine:
            row.add_widget(Widget(size_hint_x=0.2))
            row.add_widget(b)
        else:
            row.add_widget(b)
            row.add_widget(Widget(size_hint_x=0.2))
        b.bind(height=row.setter("height"))
        row.opacity = 0
        self.grid.add_widget(row)
        Animation(opacity=1, d=0.18).start(row)
        Clock.schedule_once(self.scroll_end, 0.05)
        return row

    def add_step(self, text):
        """Статус-шаг: «Ищу в Википедии…», «Сохраняю в журнал…» — виден ход работы."""
        Clock.schedule_once(lambda dt: self.add_bubble(text, step=True), 0)

    def scroll_end(self, *a):
        self.scroll.scroll_y = 0

    def system_msg(self, text):
        Clock.schedule_once(lambda dt: self.add_bubble(text, system=True), 0)

    def voice_state(self, kind):
        """Обновить кнопку микрофона: вкл/слушаю/говори/выкл/ошибка."""
        states = {"on": ("Голос: вкл", GOOD), "listening": ("Слушаю…", GOOD),
                  "speech": ("Говори…", ACCENT), "off": ("Голос: выкл", MUTED),
                  "error": ("Голос: сбой", BAD)}
        txt, col = states.get(kind, ("Голос: вкл", GOOD))
        self.mic_btn.text = txt
        self.mic_btn.background_color = col

    def add_image(self, url):
        """Картинка в чате: подгружается по сети, при ошибке тихо пропускается."""
        try:
            from kivy.uix.image import AsyncImage
            img = AsyncImage(source=url, size_hint_y=None, height=dp(190),
                             allow_stretch=True, keep_ratio=True)
            row = BoxLayout(size_hint_y=None, height=dp(190), padding=[dp(10), 0])
            row.add_widget(img)
            row.add_widget(Widget(size_hint_x=0.2))
            row.opacity = 0
            self.grid.add_widget(row)
            Animation(opacity=1, d=0.18).start(row)
            Clock.schedule_once(self.scroll_end, 0.05)
        except Exception:
            pass

    # ---------- «Товарищ думает…» ----------

    def start_thinking(self):
        if self._typing_evt is not None:
            return
        self._dotn = 0
        self._typing = Label(text="Товарищ думает", font_size=sp(12), color=MUTED,
                             halign="center", size_hint_y=None, height=dp(26))
        self._typing.bind(size=lambda i, s: setattr(i, "text_size", (s[0], None)))
        row = BoxLayout(size_hint_y=None, height=dp(26))
        row.add_widget(Widget(size_hint_x=0.3))
        row.add_widget(self._typing)
        row.add_widget(Widget(size_hint_x=0.3))
        self._typing_row = row
        self.grid.add_widget(row)
        Clock.schedule_once(self.scroll_end, 0.05)
        self._typing_evt = Clock.schedule_interval(self._typing_tick, 0.4)

    def _typing_tick(self, dt):
        self._dotn = (self._dotn + 1) % 4
        if self._typing:
            self._typing.text = "Товарищ думает" + "." * self._dotn

    def stop_thinking(self):
        if self._typing_evt is not None:
            self._typing_evt.cancel()
            self._typing_evt = None
        if self._typing_row is not None:
            try:
                self._typing_row.parent.remove_widget(self._typing_row)
            except Exception:
                pass
            self._typing_row = None
        self._typing = None

    # ---------- сеть и напоминания ----------

    def on_net_event(self, kind, t):
        msg = bot_core.NET_UP if kind == "up" else bot_core.NET_DOWN
        line = strip_emoji(__import__("random").choice(msg).format(t=t))
        Clock.schedule_once(lambda dt: self.add_bubble(line, system=True), 0)
        self.tick_status(0)

    def tick_status(self, dt):
        s = self.state["watcher"].state if self.state.get("watcher") else None
        self.net_label.text = ("проверяю сеть…" if s is None
                               else ("● сеть есть" if s else "● офлайн"))
        self.net_label.color = MUTED if s is None else (GOOD if s else (0.9, 0.55, 0.25, 1))

    def voice_dispatch(self, cmd):
        """Команда пришла голосом: показать и обработать как обычное сообщение."""
        cmd = (cmd or "").strip()
        if not cmd:
            return
        self.system_msg("Услышал голосом: «" + cmd + "»")
        self.add_bubble(cmd, mine=True)
        self.start_thinking()
        threading.Thread(target=self.worker, args=(cmd,), daemon=True).start()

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

    # ---------- клавиатура: не закрывает поле ввода ----------

    def on_focus(self, instance, focused):
        self._h_pre = Window.height
        Clock.schedule_once(lambda dt: self._kbd_adapt(focused), 0.4)

    def _kbd_adapt(self, focused):
        if focused:
            shrank = abs(Window.height - self._h_pre) > dp(24)
            if not shrank and self._kbd_pad == 0:
                # resize не сработал — сдвигаем ленту вверх вручную
                self._kbd_pad = int(Window.height * 0.40)
                self.scroll.size_hint_y = None
                self.scroll.height = max(dp(120),
                                         Window.height - dp(62) - dp(60) - self._kbd_pad)
            Clock.schedule_once(self.scroll_end, 0.05)
        else:
            if self._kbd_pad:
                self._kbd_pad = 0
                self.scroll.size_hint_y = 1
                Clock.schedule_once(self.scroll_end, 0.05)

    # ---------- отправка и обработка ----------

    def _fill_input(self, text):
        self.inp.text = text
        self.inp.focus = True

    def send_text(self, text):
        text = (text or "").strip()
        if not text:
            return
        self.add_bubble(text, mine=True)
        self.start_thinking()
        threading.Thread(target=self.worker, args=(text,), daemon=True).start()

    def send(self, *a):
        text = self.inp.text.strip()
        if not text:
            return
        self.inp.text = ""
        self.send_text(text)

    def worker(self, text):
        """Работает в отдельном потоке: логика бота не тормозит интерфейс.
        Пока бот думает — показываем шаги, которые он отдаёт через on_step."""
        try:
            self.state["on_step"] = (lambda txt: Clock.schedule_once(
                lambda dt, t=txt: self.add_step(t), 0))
            kind, cmd = split_wake(text)
            if kind == "cmd":
                text = cmd          # «чур план» -> «план»: чур — только сигнал голоса
            reply = bot_core.handle_message(text, self.mem, self.state)
            self.state["on_step"] = None
            imgs = re.findall(r"\[IMG:(\S+?)\]", reply)
            if imgs:
                reply = re.sub(r"\s*\[IMG:\S+?\]", "", reply).strip()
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
            Clock.schedule_once(lambda dt, rep=reply, im=imgs: self._finish_reply(rep, im), 0)
        except Exception as e:
            self.state["on_step"] = None
            msg = "Ой, сбой внутри: " + type(e).__name__ + " — напиши Алисе, она поправит."
            Clock.schedule_once(lambda dt, m=msg: self._finish_reply(m, [], system=True), 0)

    def _finish_reply(self, reply, imgs, system=False):
        self.stop_thinking()
        if system:
            self.add_bubble(reply, system=True)
        else:
            self.add_bubble(reply)
            for u in imgs:
                Clock.schedule_once(lambda dt, url=u: self.add_image(url), 0.15)

    def on_stop(self):
        try:
            self.watcher.stop()
        except Exception:
            pass
        try:
            self.voice.stop()
        except Exception:
            pass
        self.mem["meetings"] += 1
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
    import time as _time
    import traceback
    try:
        ChatApp().run()
    except Exception:
        err = traceback.format_exc()
        try:
            with open(os.path.join(bot_core.DATA_DIR, "crash_log.txt"), "a", encoding="utf-8") as f:
                f.write("\n=== " + datetime.now().strftime("%d.%m.%Y %H:%M:%S") + " ===\n" + err)
        except Exception:
            pass
        try:
            _crash_screen(err)
            while True:
                _time.sleep(1)
        except Exception:
            pass
