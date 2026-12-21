# -*- coding: utf-8 -*-
# ============================================================
#  КАРМАННЫЙ ТОВАРИЩ — офлайн-болталка v0.15
#  v0.11: голосовой планировщик: «задача: ...», «план», «готово: №»,
#    «удали задачу: №», «очисти задачи», напоминания по срокам задач.
#  v0.3: словарь по ссылке + автообновление при появлении сети.
#  v0.4: толковый словарь (words): «что такое X», «дай слово».
#  v0.5: интернет по умному: «прочитай:», «вики:», автодосмотр в Википедии.
#  v0.6: запись в GitHub: «гитхаб репо:», «гитхаб токен:»,
#    «запиши в гитхаб: текст» — коммит в notes.md вашего репозитория.
#  v0.7: бэкап памяти («бэкап»/«восстанови» через GitHub),
#    вечерний ритуал («как день прошёл» → дневник дней в notes.md),
#    напоминания («напомни в 21:00: текст» + уведомление Android).
#  v0.8: авто-подтяжка памяти с GitHub при первом запуске на новом телефоне,
#    публичное чтение без токена (репо публичный),
#    запрос разрешений (микрофон/камера/уведомления) — в main.py.
#  v0.9: «найди: X» — сам находит в Википедии, отвечает кратко (2–3 предложения)
#    и запоминает в свой словарь — словарь пополняется сам.
#  v0.10: поиск не только по Википедии (запасной: DuckDuckGo Instant Answer),
#    картинки статей в ответах ([IMG:...]) — в чате APK показываются картинкой.
#  v0.13: настоящий поиск по Википедии (list=search) и по ключевым словам в сети
#    (DuckDuckGo lite -> Bing, без ключей): «гугли: запрос» — топ-5 сайтов,
#    «прочитай 1..5» — прочитать страницу и сохранить в журнал знаний.
#  v0.14: журнал знаний knowledge.jsonl (лимит 100000, «лимит знаний: N»),
#    офлайн-ответы из журнала, «что нашёл» — список, «очисти знания» — стереть;
#    статус-шаги (state['on_step']): интерфейс показывает, как бот ищет и запоминает.
#  v0.15: МОЗГ-НЕЙРОСЕТЬ (ReAct-агент): «LLM: вопрос» — думает циклом
#    Thought/Action/Observation, сам вызывает инструменты (вики, поиск,
#    чтение страницы, запоминание, время), максимум 5 шагов;
#    обычные вопросы тоже уходят нейросети, если она настроена и есть сеть;
#    любой OpenAI-совместимый API: «LLM профиль: vsegpt|yandex|local»,
#    «LLM ключ/модель/адрес/каталог», тест связи «LLM статус», «LLM on/off».
#  Формат словаря (dictionary.json):
#    {
#      "words":  {"хомяк": "маленький пушистый друг"},
#      "rules":  [{"pattern": "погод", "answers": ["..."]}],
#      "jokes":  ["..."], "quotes": ["..."]
#    }
#  Python 3, только стандартная библиотека. Pydroid 3 / ПК.
# ============================================================
import json, random, re, os, socket, threading, base64, time, html
import urllib.parse, urllib.request, urllib.error
from datetime import datetime, timedelta

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
try:  # на Android/APK память кладём в папку приложения
    from jnius import autoclass
    DATA_DIR = autoclass("org.kivy.android.PythonActivity").mActivity.getFilesDir().getAbsolutePath()
except Exception:
    pass

SAVE = os.path.join(DATA_DIR, "chatbot_memory.json")
DICT_SAVE = os.path.join(DATA_DIR, "dictionary.json")
GH_REPO_FILE = os.path.join(DATA_DIR, "github_repo.txt")
GH_TOKEN_FILE = os.path.join(DATA_DIR, "github_token.txt")
KNOW_SAVE = os.path.join(DATA_DIR, "knowledge.jsonl")     # журнал знаний (построчный JSON)
KNOW_MD = os.path.join(DATA_DIR, "knowledge.md")          # человекочитаемая копия
KNOW_LIMIT_FILE = os.path.join(DATA_DIR, "knowledge_limit.txt")
KNOW_LIMIT_DEFAULT = 100000   # сколько записей хранить (меняется: «лимит знаний: N»)
KNOW_GH_MAX = 200             # сколько свежих записей выгружаем в knowledge.md/GitHub
KNOW_FILE_MAX = 100 * 1024 * 1024  # защита телефона: журнал не растёт больше 100 МБ

# публичный репозиторий, откуда бот сам подтягивает бэкап на новом телефоне
AUTO_REPO = "Ded190/pocket-friend-apk"

JOKES = [
    "Заходит программист в лифт... а этаж не работает — он же не запускал! 😄",
    "Соседка спрашивает: «Ты опять с телефоном разговариваешь?» — «Нет, я с ботом болтаю. Он хотя бы не перебивает!»",
    "Купил хомяку колёсико. Теперь у нас двое крутятся без всякого смысла.",
    "Собрался было пораньше лечь спать. Лёг в 2:00 — как и было запланировано... накануне.",
    "Что общего у диеты и багов в коде? Обещания, которые мы даём каждый понедельник.",
]

QUOTES = [
    "«Хочешь рассмешить Бога — расскажи ему о своих планах»",
    "«Деньги не приносят счастья, но плакать в «Мерседесе» удобнее»",
    "«Лучше молчать и показаться дураком, чем открыть рот и развеять все сомнения»",
    "«Проблема не в том, что у тебя мало времени, а в том, что его много у телефона»",
]

RIDDLES = [
    {"q": "Зимой и летом одним цветом. Что это?", "a": ["ель", "ёлка", "елка", "сосна"]},
    {"q": "Что становится больше, если перевернуть вверх ногами?", "a": ["число 6", "6", "шесть"]},
    {"q": "Что можно увидеть с закрытыми глазами?", "a": ["сон", "сновидение"]},
    {"q": "Два конца, два кольца, посередине гвоздик. Что это?", "a": ["ножницы"]},
]

RULES = [
    (r"^запиши в гитхаб[:\s]+(.+)", "GH_NOTE"),
    (r"^гитхаб репо[:\s]+(.+)", "GH_REPO"),
    (r"^гитхаб токен[:\s]+(.+)", "GH_TOKEN"),
    (r"^напомни в (\d{1,2}[:.]\d{2})[:\s]+(.+)", "REMIND_SET"),
    (r"^очисти напоминания", "REMIND_CLEAR"),
    (r"^задача$", "TASK_HELP"),
    (r"^задача[:\s]+(.+)", "TASK_ADD"),
    (r"^план\b", "PLAN_SHOW"),
    (r"^мои задачи|^задачи$", "TASK_LIST"),
    (r"^готово[:\s]+(\d+)", "TASK_DONE"),
    (r"^удали задачу[:\s]+(\d+)", "TASK_DEL"),
    (r"^очисти задачи", "TASK_CLEAR"),
    (r"^напоминания", "REMIND_LIST"),
    (r"^(?:бэкап|сохрани память)", "GH_BACKUP"),
    (r"^(?:восстанови|верни память)", "GH_RESTORE"),
    (r"^как день прош[eё]л|^вечерний ритуал|^ритуал", "RITUAL"),
    (r"^как мои дни|^мои дни|^дни$", "DAYS_LIST"),
    (r"^гитхаб$", "GH_INFO"),
    (r"^словарь[:\s]+(https?://\S+)", "DICT_SET"),
    (r"^обнови словарь", "DICT_UPDATE"),
    (r"^словарь$", "DICT_INFO"),
    (r"^что (?:такое|значит)\s+(.+)", "WORD_MEAN"),
    (r"^дай слово|^расскажи слово", "WORD_RANDOM"),
    (r"^сколько слов", "WORD_COUNT"),
    (r"^прочитай[:\s]+(https?://\S+)", "READ_URL"),
    (r"^прочитай\s+(\d+)$", "READ_RESULT"),
    (r"^(?:гугли|погугли в интернете|интернет)[:\s]+(.+)", "WEB_SEARCH"),
    (r"^llm\b[:\s]*(.*)", "LLM_DISPATCH"),
    (r"^(?:вики|найди|погугли)[:\s]+(.+)", "WIKI_FIND"),
    (r"^что наш[её]л|^мои знания|^знания$|^что знаю", "KNOWLEDGE_LIST"),
    (r"^очисти знания|^забудь знания", "KNOWLEDGE_CLEAR"),
    (r"^лимит знаний[:\s]+(\d+)", "KNOW_LIMIT_SET"),
    (r"что ты прочитал|какие страницы|что сохранил", "PAGES_LIST"),
    (r"^поиск[:\s]+(.+)", "SEARCH"),
    (r"^сеть$|есть ли интернет|какая сеть|интернет\?", "NET_STATUS"),
    (r"помощь|что ты умеешь|команды", "HELP"),
    (r"(?:меня зовут|я —)\s+([а-яёa-z\-]{2,})", "SET_NAME"),
    (r"как меня зовут", "MY_NAME"),
    (r"как тебя зовут|кто ты", "WHO_ARE_YOU"),
    (r"^запомни[:\s]+(.+)", "REMEMBER"),
    (r"что ты помнишь|что ты знаешь|вспомни всё", "RECALL"),
    (r"загадк", "RIDDLE"),
    (r"анекдот|шутк|смешн", "JOKE"),
    (r"цитат|задорнов|мудрост", "QUOTE"),
    (r"который час|сколько времени", "TIME"),
    (r"какое сегодня число|какой сегодня день|какая дата", "DATE"),
    (r"как (?:ты|дела)|как настроение|как жизнь", "HOW_ARE_YOU"),
    (r"кто тебя создал|кто тебя сделал|кто тебя написал", "CREATOR"),
    (r"скучн|груст|плохо|тоск|накрыло", "SAD"),
    (r"устал|вымот|нет сил", "TIRED"),
    (r"хорош|рад|супер|отличн|класс|кайф|повезло", "GOOD"),
    (r"спасибо|благодар", "THANKS"),
    (r"люблю тебя|ты лучший", "LOVE"),
    (r"привет|здравств|хай|добр(?:ый|ое) (?:день|вечер|утро)|салют", "HELLO"),
]

FALLBACKS = [
    "Хм, это не понял. Скажи по-простому: «как дела», «анекдот», «загадка» или «запомни: ...» 🙂",
    "Такие слова мне пока не знакомы — я же офлайн-бутончик 🌱 Попробуй: «как дела», «время», «цитата».",
    "Не вписался в мой маленький словарик. Могу: поговорить, пошутить, посчитать (12*7), запомнить факт или загадать загадку.",
]

NET_UP = [
    "🔔 Свежая новость: интернет вернулся ({t})! Могу открыть поиск — напиши «поиск: что угодно».",
    "🔔 Связь появилась ({t})! Мир снова ближе. «поиск: запрос» — и я открою браузер.",
]
NET_DOWN = [
    "📶 Интернет пропал ({t}). Ничего, у нас с тобой и так богатая офлайн-жизнь 🙂",
]


def pick(seq):
    return random.choice(seq)


# ---------------- сторож сети ----------------

class NetWatcher(threading.Thread):
    """Фоновый поток: раз в interval секунд проверяет сеть.
    При ПЕРЕХОДЕ (появился/пропал) печатает уведомление и запоминает
    последнее событие, чтобы бот упомянул его в следующем ответе."""

    def __init__(self, probe=None, interval=20, notify=None):
        super().__init__(daemon=True)
        self.notify = notify
        self.probe = probe or self._default_probe
        self.interval = interval
        self.state = None            # None до первой проверки
        self.last_event = None       # ("up"|"down", строка-время)
        self._stop = threading.Event()
        self.lock = threading.Lock()

    @staticmethod
    def _default_probe():
        for host in ("77.88.8.8", "8.8.8.8"):
            try:
                socket.create_connection((host, 53), timeout=2).close()
                return True
            except OSError:
                continue
        return False

    def check_once(self):
        """Одна проверка. Возвращает 'up'/'down' при ПЕРЕХОДЕ, иначе None."""
        online = bool(self.probe())
        ev = None
        with self.lock:
            if self.state is not None and online != self.state:
                ev = "up" if online else "down"
            self.state = online
        return ev

    def run(self):
        while not self._stop.wait(self.interval):
            ev = self.check_once()
            t = datetime.now().strftime("%H:%M")
            if ev == "up":
                self.last_event = ("up", t)
                if self.notify:
                    self.notify("up", t)
                else:
                    print("\n" + pick(NET_UP).format(t=t) + "\n> ", flush=True)
            elif ev == "down":
                self.last_event = ("down", t)
                if self.notify:
                    self.notify("down", t)
                else:
                    print("\n" + pick(NET_DOWN).format(t=t) + "\n> ", flush=True)

    def stop(self):
        self._stop.set()


def open_search(query):
    """Открыть поиск в браузере: на Android через Intent, иначе webbrowser."""
    url = "https://yandex.ru/search/?text=" + urllib.parse.quote(query)
    try:
        from jnius import autoclass
        Intent = autoclass("android.content.Intent")
        URI = autoclass("android.net.Uri")
        Act = autoclass("org.kivy.android.PythonActivity")
        i = Intent(Intent.ACTION_VIEW, URI.parse(url))
        Act.mActivity.startActivity(i)
        return True
    except Exception:
        try:
            import webbrowser
            return webbrowser.open(url)
        except Exception:
            return False


# ---------------- интернет: вики и страницы ----------------

def wiki_lookup(query):
    """Короткий ответ из Википедии: ищем статью (opensearch) → выжимка (summary).
    Возвращает словарь {title, extract, url} или None."""
    try:
        q = urllib.parse.quote(query.strip())
        u1 = f"https://ru.wikipedia.org/w/api.php?action=opensearch&search={q}&limit=1&format=json"
        req = urllib.request.Request(u1, headers={"User-Agent": "PocketFriend/0.5 (offline chat bot)"})
        with urllib.request.urlopen(req, timeout=10) as f:
            arr = json.loads(f.read().decode("utf-8"))
        titles = arr[1]
        if not titles:
            return None
        return wiki_summary_title(titles[0])
    except Exception:
        return None


def wiki_summary_title(title):
    """Выжимка статьи Википедии по точному названию. None при неудаче."""
    try:
        t = urllib.parse.quote(title.strip().replace(" ", "_"))
        u = f"https://ru.wikipedia.org/api/rest_v1/page/summary/{t}"
        req = urllib.request.Request(u, headers={"User-Agent": "PocketFriend/0.5 (offline chat bot)"})
        with urllib.request.urlopen(req, timeout=10) as f:
            d = json.loads(f.read().decode("utf-8"))
        extract = (d.get("extract") or "").strip()
        if not extract:
            return None
        return {
            "title": d.get("title", title),
            "extract": extract[:1200],
            "url": (d.get("content_urls") or {}).get("desktop", {}).get("page", ""),
            "image": (d.get("thumbnail") or {}).get("source") or "",
        }
    except Exception:

        return None


def brief(text, max_sents=3, max_chars=300):
    """Краткая выжимка: первые 2-3 предложения, не длиннее max_chars."""
    text = (text or "").strip()
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = " ".join(parts[:max_sents]).strip()
    if len(out) > max_chars:
        out = out[:max_chars].rsplit(" ", 1)[0] + "…"
    return out


def ddg_lookup(query):
    """Запасной поиск: DuckDuckGo Instant Answer (без ключей). None при неудаче."""
    try:
        q = urllib.parse.quote(query.strip())
        u = f"https://api.duckduckgo.com/?q={q}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(u, headers={"User-Agent": "PocketFriend/0.10 (offline chat bot)"})
        with urllib.request.urlopen(req, timeout=10) as f:
            d = json.loads(f.read().decode("utf-8"))
        text = (d.get("AbstractText") or d.get("Abstract") or "").strip()
        if not text and d.get("RelatedTopics"):
            text = (d["RelatedTopics"][0].get("Text") or "").strip()
        if not text:
            return None
        img = (d.get("Image") or "").strip()
        if img.startswith("//"):
            img = "https:" + img
        if img and not img.startswith("http"):
            img = ""
        return {"title": d.get("Heading") or query, "extract": text[:1200],
                "url": d.get("AbstractURL") or "", "image": img,
                "source": d.get("AbstractSource") or "DuckDuckGo"}
    except Exception:
        return None


def smart_lookup(query):
    """Умный поиск: сначала Википедия, если пусто — запасной. None, если нигде нет."""
    d = wiki_lookup(query)
    if d:
        d["source"] = "Википедия"
        return d
    return ddg_lookup(query)


def fetch_url_text(url, limit=4000):
    """Скачать страницу и вытащить чистый текст без тегов."""
    req = urllib.request.Request(url, headers={"User-Agent": "PocketFriend/0.5"})
    with urllib.request.urlopen(req, timeout=10) as f:
        raw = f.read(300_000)
    try:
        page = raw.decode("utf-8")
    except UnicodeDecodeError:
        page = raw.decode("cp1251", errors="ignore")
    page = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", page)
    text = re.sub(r"(?s)<[^>]+>", " ", page)
    import html as html_mod
    text = html_mod.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def remember_page(mem, url, text, title=""):
    """Сохранить страницу в память (последние 5, до 4000 знаков)."""
    pages = mem.setdefault("saved_pages", [])
    pages[:] = [p for p in pages if p.get("url") != url]
    pages.append({"url": url, "title": title, "text": text,
                  "ts": datetime.now().strftime("%d.%m %H:%M")})
    mem["saved_pages"] = pages[-5:]


def save_word_to_local(word, definition):
    """Дописать слово в локальный dictionary.json — бот учится сам."""
    try:
        d = {}
        if os.path.exists(DICT_SAVE):
            with open(DICT_SAVE, "r", encoding="utf-8") as f:
                d = json.load(f)
        words = d.setdefault("words", {})
        words[word] = definition
        with open(DICT_SAVE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False

# ---------------- статус-шаги (для красивого чата) ----------------

def step(state, text):
    """Сообщить интерфейсу «что я сейчас делаю» (main.py покажет это пузырьком).
    Безопасно: если интерфейс не назначил приёмник — тихо пропускаем."""
    f = state.get("on_step") if isinstance(state, dict) else None
    if not f:
        return
    try:
        f(str(text))
    except Exception:
        pass


# ---------------- настоящий поиск: вики + каскад поисковиков ----------------

def wiki_search(query):
    """Настоящий поиск по Википедии: до 3 подходящих статей по запросу."""
    try:
        q = urllib.parse.quote(query.strip())
        u = (f"https://ru.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}"
             f"&srlimit=3&format=json")
        req = urllib.request.Request(u, headers={"User-Agent": "PocketFriend/0.13"})
        with urllib.request.urlopen(req, timeout=10) as f:
            d = json.loads(f.read().decode("utf-8"))
        hits = d.get("query", {}).get("search", [])
        return [h.get("title", "") for h in hits if h.get("title")]
    except Exception:
        return []


def _clean_html_text(h):
    t = re.sub(r"<[^>]+>", "", h)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def _fix_result_url(url_):
    """Разворачиваем редиректы поисковиков до настоящей ссылки."""
    if url_.startswith("//"):
        url_ = "https:" + url_
    try:
        if "duckduckgo.com/l/?" in url_:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url_).query)
            if qs.get("uddg"):
                return qs["uddg"][0]
        if "bing.com/ck/a?" in url_:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url_).query)
            u = (qs.get("u") or [""])[0]
            if u.startswith("a1"):
                b = u[2:] + "=" * (-len(u[2:]) % 4)
                return base64.urlsafe_b64decode(b).decode("utf-8", errors="ignore")
    except Exception:
        pass
    return url_


def _search_ddg(query, n):
    """DuckDuckGo (lite-версия): простой HTML, без ключей."""
    q = urllib.parse.quote(query.strip())
    u = f"https://lite.duckduckgo.com/lite/?q={q}&kl=ru-ru"
    req = urllib.request.Request(
        u, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 11; SM-A315F) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
                    "Accept-Language": "ru-RU,ru;q=0.9"})
    with urllib.request.urlopen(req, timeout=12) as f:
        page = f.read(300_000).decode("utf-8", errors="ignore")
    raw_links = re.findall(r'<a[^>]+class="result-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                           page, re.S)
    if not raw_links:
        raw_links = re.findall(r'<a[^>]+href="([^"]+)"[^>]+rel="nofollow"[^>]*>(.*?)</a>',
                               page, re.S)
    snippets = re.findall(r'class="result-snippet"[^>]*>(.*?)</td>', page, re.S)
    results = []
    for i in range(min(n, len(raw_links))):
        url_, ttl = raw_links[i]
        ttl = _clean_html_text(ttl)
        if not ttl:
            continue
        if not (url_.startswith("http") or url_.startswith("//")):
            continue
        sn = _clean_html_text(snippets[i]) if i < len(snippets) else ""
        results.append({"title": ttl, "url": _fix_result_url(url_), "snippet": sn[:300]})
    return results


def _search_bing(query, n):
    """Bing: обычная страница выдачи, парсим органические блоки b_algo."""
    q = urllib.parse.quote(query.strip())
    u = f"https://www.bing.com/search?q={q}&setlang=ru&count={max(n, 10)}"
    req = urllib.request.Request(
        u, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 11; SM-A315F) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
                    "Accept-Language": "ru-RU,ru;q=0.9"})
    with urllib.request.urlopen(req, timeout=12) as f:
        page = f.read(400_000).decode("utf-8", errors="ignore")
    blocks = page.split('<li class="b_algo"')[1:]
    results = []
    for b in blocks[:n]:
        m = re.search(r'<h2[^>]*><a[^>]+href="(http[^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not m:
            continue
        ttl = _clean_html_text(m.group(2))
        if not ttl:
            continue
        sn = re.search(r'<p[^>]*>(.*?)</p>', b, re.S)
        snippet = _clean_html_text(sn.group(1))[:300] if sn else ""
        results.append({"title": ttl, "url": _fix_result_url(m.group(1)), "snippet": snippet})
    return results


def web_search(query, n=5):
    """Поиск по ключевым словам во всём интернете. Каскад движков без ключей:
    сначала DuckDuckGo, если пусто — Bing, если и там пусто — пустой список
    (тогда бот предложит открыть браузер). Возвращает [{"title","url","snippet"}]."""
    if not (query or "").strip():
        return []
    for engine in (_search_ddg, _search_bing):
        try:
            results = engine(query, n)
            if results:
                return results
        except Exception:
            continue
    return []


# ---------------- журнал знаний (jsonl + офлайн-ответы) ----------------

_gh_push_state = {"last": 0.0}


def load_knowledge():
    """Журнал знаний: построчный JSON (knowledge.jsonl). Если ключ встречался
    много раз — действует самая поздняя запись (читаем файл по порядку)."""
    kb = {}
    try:
        with open(KNOW_SAVE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                    kb[(e.get("q") or "").lower().strip()[:60]] = e
                except Exception:
                    continue
    except Exception:
        pass
    return kb


def append_knowledge(entry):
    """Дописать запись в конец журнала — быстро, без перезаписи всего файла."""
    try:
        with open(KNOW_SAVE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def knowledge_limit():
    try:
        with open(KNOW_LIMIT_FILE, "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except Exception:
        return KNOW_LIMIT_DEFAULT


def set_knowledge_limit(n):
    try:
        with open(KNOW_LIMIT_FILE, "w", encoding="utf-8") as f:
            f.write(str(n))
        return True
    except Exception:
        return False


def trim_knowledge():
    """Если журнал разросся сверх безопасного размера — переупаковка:
    оставляем самые свежие записи (не больше лимита и не больше KNOW_FILE_MAX)."""
    try:
        if not os.path.exists(KNOW_SAVE):
            return
        if os.path.getsize(KNOW_SAVE) <= KNOW_FILE_MAX:
            return
        kb = load_knowledge()
        entries = sorted(kb.values(), key=lambda e: e.get("ts", ""), reverse=True)
        limit = knowledge_limit()
        tmp = KNOW_SAVE + ".tmp"
        total, kept = 0, 0
        with open(tmp, "w", encoding="utf-8") as f:
            for e in entries:
                line = json.dumps(e, ensure_ascii=False) + "\n"
                if kept >= limit or total + len(line) > int(KNOW_FILE_MAX * 0.9):
                    break
                f.write(line)
                total += len(line)
                kept += 1
        os.replace(tmp, KNOW_SAVE)
    except Exception:
        pass


def knowledge_reply(q):
    """Ответ без сети из журнала знаний. Возвращает (текст, найдено)."""
    kb = load_knowledge()
    e = kb.get((q or "").lower().strip())
    if e:
        return (f"Сети нет, отвечаю из своих знаний ({e['ts']}):\n"
                f"📖 {e['title']}: {e['text'][:600]}"), True
    for key, e2 in kb.items():
        if key in q.lower() or q.lower() in key:
            return (f"Сети нет, но похоже это из моих знаний: «{e2['title']}»:\n"
                    f"{e2['text'][:500]}\n(для точного ответа нужен интернет)"), True
    return ("Сети нет, а в моём журнале знаний этого не было. "
            "Когда появится интернет — спроси ещё раз."), False


def knowledge_to_md(kb, max_items=KNOW_GH_MAX):
    """Человекочитаемый журнал: последние max_items записей (телефон и GitHub не грузим)."""
    entries = sorted(kb.values(), key=lambda e: e.get("ts", ""), reverse=True)
    lines = ["# Знания Карманного Товарища", "",
             f"Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')} | всего записей: {len(kb)}"
             f" | в этом файле — последние {min(len(entries), max_items)}", ""]
    for e in entries[:max_items]:
        lines.append(f"## {e.get('title') or e.get('q', '')}")
        lines.append(f"- запрос: {e.get('q', '')}")
        if e.get("url"):
            lines.append(f"- источник: {e.get('url')}")
        lines.append(f"- время: {e.get('ts', '')}")
        lines.append("")
        lines.append(e.get("text", "")[:1500])
        lines.append("")
    return "\n".join(lines)


def push_knowledge_to_github():
    """Выложить журнал в GitHub: knowledge.md (последние записи) в репозитории.
    Не чаще раза в 2 минуты, чтобы не тревожить API зря."""
    repo, token = gh_config()
    if not (repo and token):
        return ""
    if time.time() - _gh_push_state["last"] < 120:
        return ""
    kb = load_knowledge()
    ok, _ = github_put(repo, token, "knowledge.md", knowledge_to_md(kb),
                       f"PocketFriend: знания ({len(kb)} записей)")
    _gh_push_state["last"] = time.time()
    if ok:
        return f"\nОтправил в GitHub: {repo}/knowledge.md ({len(kb)} записей)."
    return "\nВ GitHub записать не вышло — запишу при следующем обновлении."


def remember_knowledge(q, title, text, url=""):
    """Записать найденное: дописать в журнал + knowledge.md + автопуш в GitHub."""
    try:
        entry = {"q": q, "title": title, "text": (text or "")[:1500], "url": url,
                 "ts": datetime.now().strftime("%d.%m.%Y %H:%M")}
        append_knowledge(entry)
        trim_knowledge()
        try:
            with open(KNOW_MD, "w", encoding="utf-8") as f:
                f.write(knowledge_to_md(load_knowledge()))
        except Exception:
            pass
        return push_knowledge_to_github()
    except Exception:
        return ""



# ================= НЕЙРОСЕТЬ-МОЗГ (ReAct-агент) — v0.15 =================
# Бот думает циклом: Thought -> Action -> Observation -> ... -> Answer.
# Работает с любым OpenAI-совместимым API (v1/chat/completions):
#   • профиль vsegpt — api.vsegpt.ru, работает из России без VPN, есть
#     бесплатные модели (DeepSeek, Qwen — с пометкой «бесплатно» в каталоге);
#   • профиль yandex — Yandex AI Studio (нужны API-ключ + идентификатор каталога);
#   • профиль local — Ollama на домашнем ПК в той же Wi-Fi-сети.
# Настройка: «LLM профиль: vsegpt», «LLM ключ: ...», «LLM модель: ...»,
# «LLM адрес: ...», «LLM каталог: ...» (для Яндекса), «LLM статус» (с тестом),
# «LLM on/off». Обычные вопросы без префикса тоже уходят нейросети,
# когда она включена и есть сеть; офлайн бот отвечает сам, как раньше.

LLM_CFG_FILE = os.path.join(DATA_DIR, "llm_config.json")
LLM_PRESETS = {
    "vsegpt": {"base_url": "https://api.vsegpt.ru/v1", "auth": "bearer",
               "model": "gpt-4o-mini"},
    "yandex": {"base_url": "https://ai.api.cloud.yandex.net/v1", "auth": "api-key",
               "model": "gpt://{folder}/yandexgpt-lite"},
    "local": {"base_url": "http://192.168.1.100:11434/v1", "auth": "none",
              "model": "qwen2.5:7b"},
}
LLM_MAX_STEPS = 5


def load_llm_cfg():
    try:
        with open(LLM_CFG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    for k in ("base_url", "model", "auth", "key", "folder"):
        cfg.setdefault(k, "")
    cfg.setdefault("on", True)
    return cfg


def save_llm_cfg(cfg):
    try:
        with open(LLM_CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def _llm_headers(cfg):
    h = {"Content-Type": "application/json"}
    scheme = cfg.get("auth") or "bearer"
    if scheme == "none":
        return h
    if scheme == "api-key":
        h["Authorization"] = "Api-Key " + cfg["key"]
    else:
        h["Authorization"] = "Bearer " + cfg["key"]
    if cfg.get("folder"):
        h["OpenAI-Project"] = cfg["folder"]
    return h


def _llm_call(cfg, messages, max_tokens=800, timeout=75):
    """Запрос к OpenAI-совместимому API. Возвращает (текст, ошибка)."""
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    body = {"model": cfg["model"], "messages": messages,
            "max_tokens": max_tokens, "temperature": 0.5, "stream": False}
    try:
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers=_llm_headers(cfg), method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8", "replace"))
        content = resp["choices"][0]["message"]["content"] or ""
        return content.strip(), ""
    except urllib.error.HTTPError as e:
        try:
            detail = e.read(400).decode("utf-8", "replace")
        except Exception:
            detail = ""
        why = {401: "ключ не принят", 402: "закончились средства на балансе",
               404: "модель или адрес не найдены", 429: "лимит запросов, подожди немного"}.get(e.code, "ошибка сервера")
        return "", f"{why} (HTTP {e.code})"
    except Exception as e:
        return "", type(e).__name__


def _strip_think(t):
    """Вырезать скрытые рассуждения, которые выдают DeepSeek и подобные модели."""
    pair = '<think>...</think>'
    open_tag, close_tag = pair.split("...")
    t = re.sub(re.escape(open_tag) + r"[\s\S]*?(?:" + re.escape(close_tag) + r"|$)",
               " ", t, flags=re.I)
    if t.lstrip().lower().startswith(open_tag):
        t = t[t.find(">") + 1:]
    return t.strip()


def _llm_system_prompt(state, mem, question):
    facts = mem.get("facts", [])[-10:]
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    return (
        "Ты — «Карманный Товарищ», дружелюбный личный бот в телефоне твоего хозяина"
        + (f" по имени {mem['name']}" if mem["name"] else "") + ". "
        "Отвечай по-русски, тепло и коротко (обычно до 120 слов), без markdown-разметки.\n"
        f"Сейчас {now}. Известные факты о хозяине: "
        + ("; ".join(facts) if facts else "пока нет") + ".\n\n"
        "Ты работаешь в цикле с инструментами. Доступные инструменты:\n"
        "• wiki <запрос> — краткая справка из Википедии;\n"
        "• web <запрос> — поиск по интернету (вернёт топ-5 сайтов);\n"
        "• read <номер результата 1..5 или ссылку> — прочитать страницу;\n"
        "• remember <текст> — запомнить важный факт о хозяине навсегда;\n"
        "• time — узнать текущие дату и время.\n\n"
        "Формат КАЖДОГО твоего ответа — строго такие строки:\n"
        "Thought: короткое рассуждение\n"
        "Action: имя_инструмента_или_answer\n"
        "Action Input: вход для инструмента, либо готовый ответ пользователю\n"
        "После каждого Action (кроме answer) ты получишь Observation — тогда продолжай.\n"
        "Если инструменты не нужны, сразу давай Action: answer с готовым ответом.\n"
        "Ничего вне этого формата не пиши."
    )


def _llm_parse(out):
    """Разобрать Thought/Action/Action Input/Answer в ответе модели."""
    t = _strip_think(out)
    res = {"thought": "", "action": "", "arg": "", "final": ""}
    m = re.search(r"^\s*(?:thought|мысль)\s*[:\-]\s*(.+)$", t, re.I | re.M)
    if m:
        res["thought"] = m.group(1).strip()
    m_act = re.search(r"^\s*(?:action|действие)\s*[:\-]\s*([\wа-яё]+)", t, re.I | re.M)
    m_in = re.search(r"^\s*(?:action\s*input|вход)\s*[:\-]\s*(.*)$", t, re.I | re.M)
    m_fin = re.search(r"^\s*(?:final\s*answer|ответ|answer)\s*[:\-]\s*(.+)$",
                      t, re.I | re.M | re.S)
    if m_act:
        a = m_act.group(1).lower()
        if a in ("answer", "ответ", "final"):
            res["final"] = (m_fin.group(1) if m_fin else
                            (m_in.group(1) if m_in else "")).strip()
            return res
        res["action"] = a
        res["arg"] = (m_in.group(1).strip() if m_in else "")
        return res
    if m_fin:
        res["final"] = m_fin.group(1).strip()
    return res


def _llm_run_tool(action, arg, state, mem):
    """Выполнить инструмент агента, вернуть текст-наблюдение (Observation)."""
    a = action.lower()
    if a in ("wiki", "вики", "wikipedia"):
        titles = wiki_search(arg)
        if not titles:
            return "В Википедии ничего не нашлось по запросу «" + arg + "»."
        title = titles[0]
        brief = ""
        w = state.get("watcher")
        if w and w.state:
            page = wiki_summary_title(title)
            if page:
                brief = page.get("extract") or ""
        obs = (f"Статья «{title}»: {brief}" if brief
               else f"В Википедии есть статья «{title}» (краткого текста не добыл).")
        return obs[:900]
    if a in ("web", "поиск", "search", "гугли"):
        res = web_search(arg)
        state["last_web_results"] = res
        state["last_web_query"] = arg
        if not res:
            return "Поисковики ничего не вернули."
        lines = []
        for i, r in enumerate(res[:5], 1):
            lines.append(f"{i}. {r.get('title', '')} — {r.get('snippet', '')} ({r.get('url', '')})")
        return "\n".join(lines)[:1300]
    if a in ("read", "прочитай"):
        arg = (arg or "").strip()
        num = re.match(r"^(\d+)$", arg)
        if num and state.get("last_web_results"):
            idx = int(num.group(1)) - 1
            lst = state["last_web_results"]
            if 0 <= idx < len(lst):
                arg = lst[idx].get("url", "")
        if not arg.startswith("http"):
            return "Не понял, что читать: нужен номер результата поиска (1..5) или ссылка."
        txt = fetch_url_text(arg, limit=2500)
        return (txt[:2000] if txt else "Страницу прочитать не удалось.")
    if a in ("remember", "запомни"):
        arg = (arg or "").strip()
        if arg:
            mem["facts"].append(arg[:200])
            save_mem(mem)
            return f"Факт сохранён: «{arg[:100]}»"
        return "Пустой факт — запоминать нечего."
    if a in ("time", "время"):
        return f"Сейчас {datetime.now().strftime('%d.%m.%Y %H:%M')}."
    return f"Неизвестный инструмент «{a}». Доступны: wiki, web, read, remember, time."


def llm_reply(state, mem, question):
    """Главный ReAct-цикл: до LLM_MAX_STEPS шагов с инструментами."""
    cfg = load_llm_cfg()
    w = state.get("watcher")
    if w is not None and w.state is False:
        return ("Сейчас офлайн — нейросети нужен интернет. Зато я весь твой офлайн: "
                "скажи «помощь» 🙂")
    if not cfg.get("on"):
        return "Нейросеть выключена. Скажи «LLM on», чтобы включить."
    if not cfg.get("key") and cfg.get("auth") != "none":
        return ("Мозг ещё не подключён. Порядок такой:\n"
                "1) регистрация на vsegpt.ru — дадут тестовые кредиты и API-ключ;\n"
                "2) скажи мне: «LLM профиль: vsegpt» и «LLM ключ: <ключ>»;\n"
                "3) дальше просто пиши вопрос — или «LLM: вопрос».")
    _on_step = state.get("on_step")
    def _say(txt):
        if _on_step:
            try:
                _on_step(txt)
            except Exception:
                pass
    model = cfg.get("model") or "?"
    _say(f"🤖 Спрашиваю нейросеть ({model})…")
    messages = [{"role": "system", "content": _llm_system_prompt(state, mem, question)},
                {"role": "user", "content": question}]
    extra = []
    used = []
    for _ in range(LLM_MAX_STEPS):
        out, err = _llm_call(cfg, messages + extra)
        if err:
            return ("Нейросеть молчит: " + err + ". Проверь «LLM статус», ключ и сеть — "
                    "а обычные команды у меня и без неё работают.")
        p = _llm_parse(out)
        if p["final"]:
            ans = p["final"]
            if not ans:
                ans = _strip_think(out) or "…(модель ответила пустотой)"
            return (ans[:2500] + "…") if len(ans) > 2500 else ans
        if p["action"]:
            names = {"wiki": "Смотрю в Википедии…", "web": "Ищу по сайтам…",
                     "read": "Читаю страницу…", "remember": "Запоминаю факт…",
                     "time": "Смотрю время…"}
            _say("🛠 " + names.get(p["action"], "Выполняю: " + p["action"]))
            obs = _llm_run_tool(p["action"], p["arg"], state, mem)
            extra.append({"role": "assistant", "content": out})
            extra.append({"role": "user", "content": "Observation: " + obs})
            used.append(p["action"])
            continue
        extra.append({"role": "assistant", "content": out})
        extra.append({"role": "user", "content":
                      "Ответь только финальным ответом в формате:\n"
                      "Answer: <твой ответ пользователю>"})
    return ("Нейросеть закрутилась (" + (", ".join(used) if used else "без инструментов")
            + ") и за 5 шагов не добралась до ответа. Спроси иначе — или «LLM: вопрос» ещё раз.")


def _mask_key(k):
    return (k[:4] + "…" + k[-4:]) if len(k) > 8 else "•••"


def llm_status():
    cfg = load_llm_cfg()
    s = ("Нейросеть: " + ("вкл" if cfg.get("on") else "выкл") + "\n"
         "Адрес: " + (cfg.get("base_url") or "—") + "\n"
         "Модель: " + (cfg.get("model") or "—") + "\n"
         "Ключ: " + (_mask_key(cfg["key"]) if cfg.get("key") else "—"))
    if cfg.get("folder"):
        s += "\nКаталог: " + cfg["folder"]
    if cfg.get("key") or cfg.get("auth") == "none":
        ping, err = _llm_call(cfg, [{"role": "user",
                                     "content": "Ответь ровно одним словом: ОК"}],
                              max_tokens=10, timeout=40)
        s += ("\nТест: ответ «" + (ping or "").strip()[:20] + "» — связь есть ✅"
              if not err else "\nТест: не отвечает — " + err)
    return s


def llm_dispatch(rest, mem, state):
    rest = (rest or "").strip()
    if not rest or re.match(r"^(помощь|что умеешь|\?)$", rest, re.I):
        return ("Мозг-нейросеть: скажи «LLM: вопрос» — я подумаю циклом (Thought/Action),\n"
                "сам поищу в Википедии и интернете, прочитаю страницу и отвечу.\n"
                "Обычные вопросы без «LLM:» тоже уйдут нейросети, когда она настроена.\n"
                "Настройка: «LLM профиль: vsegpt» (или yandex, local — Ollama на ПК),\n"
                "«LLM ключ: ...», «LLM модель: ...», «LLM адрес: ...»,\n"
                "«LLM каталог: ...» (для Яндекса), «LLM on/off», «LLM статус» — с тестом связи.")
    m = re.match(r"^(on|off|вкл|выкл)$", rest, re.I)
    if m:
        cfg = load_llm_cfg()
        cfg["on"] = m.group(1).lower() in ("on", "вкл")
        save_llm_cfg(cfg)
        return ("Нейросеть включена: обычные вопросы теперь идут к ней (нужны сеть и ключ)."
                if cfg["on"] else "Нейросеть выключена: снова отвечаю сам, офлайново.")
    if re.match(r"^статус", rest, re.I):
        return llm_status()
    m = re.match(r"^ключ[:\s]+(.+)$", rest, re.I)
    if m:
        cfg = load_llm_cfg()
        cfg["key"] = m.group(1).strip()
        save_llm_cfg(cfg)
        return "Ключ сохранён: " + _mask_key(cfg["key"]) + " 🔑 «LLM статус» — проверю связь."
    m = re.match(r"^модель[:\s]+(.+)$", rest, re.I)
    if m:
        cfg = load_llm_cfg()
        cfg["model"] = m.group(1).strip()
        save_llm_cfg(cfg)
        return ("Модель: " + cfg["model"] + ". Теперь спроси что-нибудь: "
                "«LLM: почему небо голубое».")
    m = re.match(r"^(?:адрес|url)[:\s]+(\S+)$", rest, re.I)
    if m:
        cfg = load_llm_cfg()
        cfg["base_url"] = m.group(1).strip().rstrip("/")
        save_llm_cfg(cfg)
        return "Адрес API: " + cfg["base_url"]
    m = re.match(r"^каталог[:\s]+(\S+)$", rest, re.I)
    if m:
        cfg = load_llm_cfg()
        cfg["folder"] = m.group(1).strip()
        if not cfg.get("model") or "{folder}" in cfg.get("model", ""):
            cfg["model"] = f"gpt://{cfg['folder']}/yandexgpt-lite"
        save_llm_cfg(cfg)
        return f"Каталог Яндекса: {cfg['folder']}. Модель: {cfg['model']}."
    m = re.match(r"^профиль[:\s]+(\S+)$", rest, re.I)
    if m:
        name = m.group(1).strip().lower()
        if name not in LLM_PRESETS:
            return "Такого профиля нет. Есть: vsegpt, yandex, local."
        p = dict(LLM_PRESETS[name])
        cfg = load_llm_cfg()
        cfg["base_url"] = p["base_url"]
        cfg["auth"] = p["auth"]
        if "{folder}" in p["model"]:
            cfg["model"] = p["model"].format(folder=cfg.get("folder") or "ВАШ_КАТАЛОГ")
        else:
            cfg["model"] = p["model"]
        save_llm_cfg(cfg)
        if name == "vsegpt":
            return ("Профиль VseGPT: адрес " + cfg["base_url"] + ", модель " + cfg["model"]
                    + ". Теперь «LLM ключ: <ключ из личного кабинета>» — и полетели 🚀")
        if name == "yandex":
            return ("Профиль Яндекс AI Studio: адрес " + cfg["base_url"] +
                    ". Нужны ключ и каталог: «LLM ключ: <API-ключ>», «LLM каталог: <id каталога>». "
                    "Ключ там с приставкой Api-Key — я сам оформлю заголовок.")
        return ("Профиль Ollama: адрес " + cfg["base_url"] + ", модель " + cfg["model"]
                + ". Подправь IP своего ПК: «LLM адрес: http://192.168.x.x:11434/v1». "
                  "Ключ не нужен: авторизация уже выключена.")
    return llm_reply(state, mem, rest)


# ---------------- GitHub: запись в ваш репозиторий ----------------

def gh_config():
    """Прочитать настройки GitHub из локальных файлов."""
    repo = token = None
    try:
        with open(GH_REPO_FILE, "r", encoding="utf-8") as f:
            repo = f.read().strip()
    except Exception:
        pass
    try:
        with open(GH_TOKEN_FILE, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except Exception:
        pass
    return repo, token


def github_get(repo, token, path):
    """Прочитать файл из репозитория. Возвращает (sha, content) или (None, None)."""
    try:
        url = f"https://api.github.com/repos/{repo}/contents/{path}"
        headers = {"User-Agent": "PocketFriend/0.8",
                   "Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = f"token {token}"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as f:
            d = json.loads(f.read().decode("utf-8"))
        return d.get("sha"), base64.b64decode(d.get("content", "")).decode("utf-8")
    except Exception:
        return None, None


def read_backup():
    """Скачать бэкап памяти: сначала с токеном (если есть), затем публично."""
    repo, token = gh_config()
    repo = repo if (repo and "/" in repo) else AUTO_REPO
    if token:
        _, content = github_get(repo, token, "memory-backup.json")
        if content:
            return content
    _, content = github_get(repo, None, "memory-backup.json")
    return content


def github_put(repo, token, path, content, message):
    """Создать или обновить файл в репозитории. Возвращает (ok, reply)."""
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {"Authorization": f"token {token}",
               "User-Agent": "PocketFriend/0.7",
               "Accept": "application/vnd.github+json"}
    sha = None
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as f:
            d = json.loads(f.read().decode("utf-8"))
        sha = d.get("sha")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return False, f"Гитхаб не пустил ({e.code}): проверь токен и его права."
    except Exception as e:
        return False, f"Гитхаб не отвечает: {type(e).__name__}. Проверь сеть."
    data = {"message": message,
            "content": base64.b64encode(content.encode("utf-8")).decode()}
    if sha:
        data["sha"] = sha
    try:
        req = urllib.request.Request(
            url, data=json.dumps(data).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"}, method="PUT")
        with urllib.request.urlopen(req, timeout=15) as f:
            f.read()
        return True, f"Готово: {repo}/{path} ✍️ Смотри коммит в репозитории."
    except Exception as e:
        return False, f"Записать не вышло: {type(e).__name__}. Проверь токен (нужно Contents: write)."


def github_write_note(text):
    """Дописать запись в notes.md вашего репозитория через GitHub API."""
    repo, token = gh_config()
    if not repo or not token:
        return ("Гитхаб не настроен. Скажи мне: «гитхаб репо: Ded190/имя» и\n"
                "«гитхаб токен: ...» — токен создаётся на github.com в настройках\n"
                "разработчика (право Contents: write для одного репозитория).")
    if "/" not in repo:
        return "Формат репозитория: имя/репо, например Ded190/moya-baza"
    stamp = datetime.now().strftime("%d.%m.%Y %H:%M")
    _, old = github_get(repo, token, "notes.md")
    old = old if old else ""
    new_content = (old.rstrip("\n") + ("\n\n" if old else "")
                   + f"## {stamp}\n{text}\n")
    ok, msg = github_put(repo, token, "notes.md", new_content, f"PocketFriend: {stamp}")
    return msg


def android_notify(title, text):
    """Системное уведомление Android через pyjnius. True при успехе."""
    try:
        from jnius import autoclass
        Context = autoclass("android.content.Context")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        String = autoclass("java.lang.String")
        NotificationManager = autoclass("android.app.NotificationManager")
        nm = PythonActivity.mActivity.getSystemService(Context.NOTIFICATION_SERVICE)
        try:
            NotificationChannel = autoclass("android.app.NotificationChannel")
            channel = NotificationChannel(String("pocket_friend"),
                                          String("Карманный Товарищ"),
                                          NotificationManager.IMPORTANCE_DEFAULT)
            nm.createNotificationChannel(channel)
            NotificationBuilder = autoclass("android.app.Notification$Builder")
            b = NotificationBuilder(PythonActivity.mActivity, String("pocket_friend"))
        except Exception:
            NotificationBuilder = autoclass("android.app.Notification$Builder")
            b = NotificationBuilder(PythonActivity.mActivity)
        b.setContentTitle(String(title))
        b.setContentText(String(text))
        b.setSmallIcon(PythonActivity.mActivity.getApplicationInfo().icon)
        b.setAutoCancel(True)
        nm.notify(1001, b.build())
        return True
    except Exception:
        return False


RITUAL_Q = [
    "Что сегодня было хорошего?",
    "Что было сложного или не вышло?",
    "Оцени день от 1 до 10:",
]


def due_reminders(mem):
    """Проверить напоминания; вернуть список сработавших текстов."""
    now = datetime.now()
    nmins = now.hour * 60 + now.minute
    fired, keep = [], []
    for r in mem.get("reminders", []):
        try:
            hh, mm = map(int, r["time"].split(":"))
            tmin = hh * 60 + mm
        except Exception:
            continue
        if not r.get("fired") and nmins >= tmin:
            fired.append(f"⏰ {r['time']} — {r['text']}")
            r["fired"] = True
        keep.append(r)
    mem["reminders"] = keep
    return fired


# ---------------- планировщик задач (план, сроки) ----------------

WEEKDAYS = {
    "понедельник": 0, "вторник": 1, "среду": 2, "четверг": 3,
    "пятницу": 4, "субботу": 5, "воскресенье": 6,
    "пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6,
}
DAYPART = {"утра": 9, "утром": 9, "дня": 13, "днём": 13, "днем": 13,
           "к обеду": 13, "в обед": 13, "вечера": 19, "вечером": 19,
           "ночи": 23, "ночью": 23, "в ночи": 23}
WORD_NUM = {"один": 1, "одну": 1, "два": 2, "две": 2, "двух": 2, "три": 3, "трёх": 3,
            "четыре": 4, "четырёх": 4, "пять": 5, "пяти": 5, "шесть": 6, "шести": 6,
            "семь": 7, "семи": 7, "восемь": 8, "восьми": 8, "девять": 9, "девяти": 9,
            "десять": 10, "десяти": 10}

def _cut(text, m):
    return (text[:m.start()] + " " + text[m.end():])

def _clean_task_text(text):
    if re.search(r"срочн", text.lower()):
        text = re.sub(r"срочн[а-яё]*[!.,]?", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" .,:;!?-–—«»\"")

def parse_when(raw):
    """Вытащить из текста задачи срок (datetime|None), длительность в часах (float|None),
    флаг «срочно». Остаток строки — само дело."""
    text = (raw or "").strip()
    urgent = bool(re.search(r"срочн", text.lower()))
    dur = None

    md = re.search(r"(?:на|в течение)\s+(полчаса|пару часов|полтора часа|полутора часов|(\d+|один|одну|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|двух|трёх|четырёх|пяти|шести|семи|восьми|девяти|десяти)\s*(минут(?:[ыуа]|е|ой|ам|ами|ах)?|мин\b|час(?:ов|а|у|ом|ах|ами|е)?|ч\b|дн(?:ей|я|ём|ем)|день)|час(?:а|у|ов)?)",
                   text, re.I)
    if md:
        w = md.group(1).lower()
        if w == "полчаса":
            dur = 0.5
        elif w == "пару часов":
            dur = 2.0
        elif w in ("полтора часа", "полутора часов"):
            dur = 1.5
        elif w in ("час", "часа", "часу", "часов"):
            dur = 1.0
        else:
            num = md.group(2); u = (md.group(3) or "").lower()
            n = WORD_NUM.get(num.lower()) or float(num)
            if u.startswith("мин"):
                dur = n / 60.0
            elif u.startswith("дн"):
                dur = n * 24.0
            else:
                dur = float(n)
        text = _cut(text, md)

    now = datetime.now()

    rel = re.search(r"через\s+(полчаса|пару часов|полтора часа|полутора часов|(\d+|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять|двух|трёх|четырёх|пяти|шести|семи|восьми|девяти|десяти)\s*(минут(?:[ыуа]|е|ой|ам|ами|ах)?|мин\b|час(?:ов|а|у|ом|ах|ами|е)?|час\b|дн(?:ей|я|ём|ем)|день)?|час(?:а|у)?)", text, re.I)
    if rel:
        w = rel.group(1).lower(); u = (rel.group(3) or "").lower()
        if w == "полчаса":
            mins = 30
        elif w == "пару часов":
            mins = 120
        elif w in ("полтора часа", "полутора часов"):
            mins = 90
        elif w in ("час", "часа", "часу"):
            mins = 60
        else:
            num = rel.group(2)
            n = WORD_NUM.get(num.lower()) or float(num)
            mins = n * 60 if u.startswith(("час", "ч")) else (n * 1440 if u.startswith("дн") else n)
        text = _cut(text, rel)
        return now + timedelta(minutes=mins), dur, _clean_task_text(text), urgent

    hh = mm = None
    day_off = 0
    wday = None

    mw = re.search(r"в\s+(понедельник|вторник|среду|среды|четверг|четверга|пятницу|пятницы|субботу|субботы|воскресенье|воскресенья|пн\b|вт\b|ср\b|чт\b|пт\b|сб\b|вс\b)",
                   text, re.I)
    if mw:
        key = mw.group(1).lower().rstrip("уа")  # «пятницу»/«среду» -> базовая форма не нужна: словарь уже покрывает
        wd = WEEKDAYS.get(mw.group(1).lower())
        if wd is None:
            wd = WEEKDAYS.get(mw.group(1).lower().replace("ы", "у"))
        wday = wd if wd is not None else 0
        text = _cut(text, mw)

    mday = re.search(r"\b(послезавтра|завтра|сегодня)\b", text, re.I)
    if mday:
        day_off = {"завтра": 1, "послезавтра": 2, "сегодня": 0}[mday.group(1).lower()]
        text = _cut(text, mday)

    mdp = re.search(r"(утром|вечером|ночью|в ночи|днём|днем|к обеду|в обед)", text, re.I)
    if mdp:
        hh = DAYPART[mdp.group(1).lower()]
        text = _cut(text, mdp)

    if hh is None:
        mt = re.search(r"в\s+(\d{1,2})(?::(\d{2}))?(?:\s*(утра|дня|вечера|ночи))?(?!\d)", text, re.I)
        if not mt:
            mt = re.search(r"(?<!\d)(\d{1,2})[:.](\d{2})(?!\d)", text)
            if mt:
                h2, m2 = int(mt.group(1)), int(mt.group(2))
                if 0 <= h2 < 24 and 0 <= m2 < 60:
                    hh, mm = h2, m2
                    text = _cut(text, mt)
                mt = None
        if mt:
            h2 = int(mt.group(1))
            m2 = int(mt.group(2)) if mt.group(2) else 0
            p = (mt.group(3) or "").lower()
            if p in ("вечера", "ночи") and h2 < 12:
                h2 += 12
            if p == "ночи" and h2 == 12:
                h2 = 0
            if 0 <= h2 < 24 and 0 <= m2 < 60:
                hh, mm = h2, m2
                text = _cut(text, mt)

    if wday is not None:
        base = now.date()
        delta = (wday - base.weekday()) % 7
        d = base + timedelta(days=delta)
        cand = datetime(d.year, d.month, d.day, hh if hh is not None else 9, mm or 0)
        if cand <= now:
            cand += timedelta(days=7)
        return cand, dur, _clean_task_text(text), urgent

    if day_off and (hh is not None or day_off in (1, 2)):
        d = now.date() + timedelta(days=day_off)
        h2 = hh if hh is not None else 12
        dt = datetime(d.year, d.month, d.day, h2, mm or 0)
        if dt <= now:
            dt += timedelta(days=1)
        return dt, dur, _clean_task_text(text), urgent

    if hh is not None:
        dt = now.replace(hour=hh, minute=mm or 0, second=0, microsecond=0)
        if dt <= now:
            dt += timedelta(days=1)
        return dt, dur, _clean_task_text(text), urgent

    return None, dur, _clean_task_text(text), urgent

def _human_time(dt):
    return dt.strftime("%H:%M")

def _human_delta(minutes):
    if minutes < 1:
        return "уже пора"
    if minutes < 60:
        return f"{int(round(minutes))} мин"
    h = int(minutes // 60); m = int(minutes % 60)
    return f"{h} ч" + (f" {m} мин" if m else "")

def plan_add(mem, raw):
    dt, dur, text, urgent = parse_when(raw)
    if not text:
        return "А что за дело? Формат: «задача: завтра в 14:00: помыть машину на 2 часа»"
    mem.setdefault("tasks", [])
    used = [t.get("id", 0) for t in mem["tasks"]]
    if "task_next" in mem:
        tid = int(mem["task_next"])
        if tid in used:
            tid = max(used) + 1
    elif used:
        tid = max(used) + 1
    else:
        tid = 1
    mem["task_next"] = tid + 1
    t = {"id": tid, "text": text, "dur": round(dur if dur else 1.0, 2), "done": False,
         "urgent": urgent, "created": datetime.now().strftime("%d.%m.%Y %H:%M")}
    if dt:
        t["due"] = dt.strftime("%d.%m.%Y %H:%M")
    mem["tasks"].append(t)
    save_mem(mem)
    parts = [f"Записал задачу №{tid}: «{text}»"]
    if dt:
        parts.append(f"срок: {dt.strftime('%d.%m')} в {dt.strftime('%H:%M')}")
    parts.append(f"работа: {(dur if dur else 1.0):g} ч")
    if urgent:
        parts.append("СРОЧНО")
    reply = ", ".join(parts) + "."
    if dt:
        reply += "\nНапомню, когда пора начинать (пока я открыт — с уведомлением)."
    else:
        reply += "\nБез срока — положу в раздел «потом»."
    return reply

def plan_show(mem):
    items = []
    for t in mem.get("tasks", []):
        if t.get("done"):
            continue
        try:
            due = datetime.strptime(t["due"], "%d.%m.%Y %H:%M") if t.get("due") else None
        except Exception:
            due = None
        items.append((t, due))
    if not items:
        return ("Задач нет. Добавь: «задача: завтра в 14:00: помыть машину на 2 часа».\n"
                "Потом скажи «план» — разложу по очереди.")
    items.sort(key=lambda x: (x[1] or datetime(2999, 12, 31, 23, 59), 0 if x[0].get("urgent") else 1))
    now = datetime.now()
    groups = [("ПРОСРОЧЕНО", []), ("СЕЙЧАС (ближайшие 2 часа)", []), ("ПОПОЗЖЕ СЕГОДНЯ", []),
              ("ЗАВТРА", []), ("ПОТОМ", []), ("БЕЗ СРОКА", [])]
    for t, due in items:
        if due is None:
            groups[5][1].append((t, due))
        elif due < now:
            groups[0][1].append((t, due))
        elif due <= now + timedelta(hours=2):
            groups[1][1].append((t, due))
        elif due.date() == now.date():
            groups[2][1].append((t, due))
        elif due.date() == (now + timedelta(days=1)).date():
            groups[3][1].append((t, due))
        else:
            groups[4][1].append((t, due))
    out = ["МОЙ ПЛАН:"]
    for gname, g in groups:
        if not g:
            continue
        out.append(gname + ":")
        for t, due in g:
            tid = t.get("id", "?")
            if due is None:
                out.append(f"{tid}. «{t['text']}»")
                continue
            mins = (due - now).total_seconds() / 60.0
            dur = float(t.get("dur", 1) or 1)
            if due < now:
                out.append(f"{tid}. «{t['text']}» — срок был {due.strftime('%H:%M')} ({_human_delta(-mins)} назад)")
            else:
                mark = "! " if t.get("urgent") else ""
                s_mins = mins - dur * 60
                if s_mins > 5:
                    tail = f", начни после {_human_time(due - timedelta(hours=dur))}"
                else:
                    tail = ", пора начинать!"
                out.append(f"{tid}. {mark}до {due.strftime('%H:%M')} "
                           f"{'' if due.date() == now.date() else due.strftime('%d.%m') + ' '}"
                           f"— «{t['text']}» (осталось {_human_delta(mins)}{tail})")
    out.append("Закрыть: «готово: №» | Все задачи: «задачи» | Убрать всё: «очисти задачи»")
    return "\n".join(out)

def due_tasks(mem):
    """Проверить задачи по срокам; вернуть сообщения для чата/уведомлений.
    Флаги notified_* обновляет, но сохранение делает вызывающий код."""
    now = datetime.now()
    fired = []
    for t in mem.get("tasks", []):
        if t.get("done") or not t.get("due"):
            continue
        try:
            due = datetime.strptime(t["due"], "%d.%m.%Y %H:%M")
        except Exception:
            continue
        dur = float(t.get("dur", 1) or 1)
        start = due - timedelta(hours=dur)
        if now >= due:
            if not t.get("notified_due"):
                fired.append(f"СРОК! «{t['text']}» — план был до {due.strftime('%H:%M')}")
                t["notified_due"] = True
        elif now >= start:
            if not t.get("notified_start"):
                fired.append(f"Начинай: «{t['text']}» — успеть до {due.strftime('%H:%M')}")
                t["notified_start"] = True
        elif now >= due - timedelta(minutes=60):
            if not t.get("notified_soon"):
                fired.append(f"Через час срок: «{t['text']}»")
                t["notified_soon"] = True
    if fired:
        save_mem(mem)
    return fired


# ---------------- словарь ----------------

def download_dict(url):
    """Скачать словарь по ссылке, проверить и сохранить локально."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PocketFriend/0.5"})
        with urllib.request.urlopen(req, timeout=10) as f:
            raw = f.read(200_000)  # максимум 200 КБ — за счёт врождённой вежливости
        d = json.loads(raw.decode("utf-8"))
        rules = d.get("rules", [])
        if not isinstance(rules, list):
            return "Словарь не годится: поле «rules» должно быть списком.", None
        if len(rules) > 100:
            return "Слишком много правил (максимум 100) — укороти словарь.", None
        with open(DICT_SAVE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        return f"Словарь скачал и сохранил: {len(rules)} правил 📚 (обновлено {datetime.now().strftime('%H:%M')})", d
    except Exception as e:
        return f"Словарь не скачался: {type(e).__name__}. Проверь ссылку и сеть.", None


def apply_dict(state, data):
    """Применить словарь: скомпилировать правила, добавить шутки/цитаты/слова."""
    cr = []
    ca = {}
    for i, item in enumerate(data.get("rules", [])):
        try:
            if not isinstance(item, dict) or not isinstance(item["pattern"], str):
                continue
            answers = item["answers"]
            if isinstance(answers, list) and answers:
                kind = f"CUSTOM_{i}"
                cr.append((re.compile(item["pattern"], re.IGNORECASE), kind))
                ca[kind] = answers
        except Exception:
            continue
    state["custom_rules"] = cr
    state["custom_answers"] = ca
    state["extra_jokes"] = [j for j in data.get("jokes", []) if isinstance(j, str)]
    state["extra_quotes"] = [q for q in data.get("quotes", []) if isinstance(q, str)]
    words = data.get("words", {})
    if isinstance(words, dict):
        state["dict_words"] = {str(k).lower(): str(v) for k, v in words.items() if isinstance(v, (str, int, float))}
    return len(cr)


# ---------------- память и правила ----------------

def load_mem():
    m = {"name": None, "facts": [], "meetings": 0, "last_seen": None, "log": [], "saved_pages": []}
    try:
        with open(SAVE, "r", encoding="utf-8") as f:
            m.update(json.load(f))
    except Exception:
        pass
    return m


def save_mem(m):
    try:
        with open(SAVE, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def math_answer(text):
    mm = re.search(r"\d[\d\s.,+\-*/()]*\d|\d", text)
    if not mm:
        return None
    expr = mm.group(0).replace(" ", "").replace(",", ".")
    if not re.fullmatch(r"[0-9.\-+*/()]+", expr):
        return None
    if not any(op in expr for op in "+-*/"):
        return None
    try:
        val = eval(expr)  # безопасно: строка только из цифр и операторов
        if abs(val) < 10 ** 15:
            res = round(val, 6)
            if res == int(res):
                res = int(res)
            return f"Считаю на пальцах... {expr} = {res} 🧮"
    except Exception:
        return "Тут арифметика сломалась — напиши проще, например 12*17"
    return None


def handle_message(text, mem, state):
    low = text.strip().lower()
    if not low:
        return pick(["Скажи что-нибудь — я весь внимание 👂", "Тишина... даже хомяк слышен. Скажи «помощь», если что."])
    mem["log"] = (mem["log"] + [text.strip()])[-20:]

    if state.get("ritual") is not None:
        rit = state["ritual"]
        if low in ("отмена", "стоп", "отмена ритуала", "закончить", "хватит"):
            state["ritual"] = None
            return "Ладно, ритуал отложен. Вернёмся, когда захочешь 🙂"
        rit["answers"].append(text.strip())
        rit["step"] += 1
        if rit["step"] < len(RITUAL_Q):
            return f"Принял. Вопрос {rit['step'] + 1} из 3: {RITUAL_Q[rit['step']]}"
        good, hard, score = rit["answers"]
        state["ritual"] = None
        day = datetime.now().strftime("%d.%m.%Y")
        mem.setdefault("days", [])
        mem["days"] = [d for d in mem["days"] if d.get("date") != day]
        mem["days"].append({"date": day, "good": good, "hard": hard, "score": score})
        mem["days"] = mem["days"][-30:]
        save_mem(mem)
        reply = f"Спасибо! День записал 🌙\nХорошее: {good}\nСложное: {hard}\nОценка: {score}/10"
        if gh_config() == (None, None) or not all(gh_config()):
            reply += "\nХочешь дублировать в GitHub? Скажи «гитхаб» — подскажу настройку."
        else:
            gh_reply = github_write_note(
                f"Вечер {day} — хорошо: {good} | сложное: {hard} | оценка: {score}/10")
            reply += "\n" + gh_reply
        return reply

    if state.get("riddle") is not None:
        r = state["riddle"]
        if any(a in low for a in r["a"]) or "сдаюсь" in low or "не знаю" in low:
            state["riddle"] = None
            if any(a in low for a in r["a"]):
                return pick(["Точно! 🎉 Ты головастик!", f"Верно: «{r['a'][0]}». Ещё загадку? Скажи «загадка»."])
            return f"Сдаёшься? Ладно: это «{r['a'][0]}» 🙂 Ещё одна — скажи «загадка»."
        return "Это не то... Попробуй ещё или скажи «сдаюсь» 🤔"

    for pattern, kind in RULES:
        match = re.search(pattern, low)
        if not match:
            continue
        if kind in ("DICT_SET", "READ_URL", "SEARCH", "WIKI_FIND", "GH_NOTE", "GH_REPO", "GH_TOKEN"):
            match = re.search(pattern, text)  # регистр важен: ссылки и токены чувствительны к нему
        if kind == "GH_REPO":
            val = match.group(1).strip()
            if "/" not in val:
                return "Формат: имя/репозиторий, например Ded190/moya-baza"
            try:
                with open(GH_REPO_FILE, "w", encoding="utf-8") as f:
                    f.write(val)
                return f"Репозиторий записал: {val} 📂 Теперь токен: «гитхаб токен: ...»"
            except Exception as e:
                return f"Не смог сохранить файл настроек: {type(e).__name__}"
        if kind == "GH_TOKEN":
            val = match.group(1).strip()
            try:
                with open(GH_TOKEN_FILE, "w", encoding="utf-8") as f:
                    f.write(val)
                return "Токен сохранил в папку приложения — он не попадёт в код и не покажется нигде 🔒"
            except Exception as e:
                return f"Не смог сохранить файл настроек: {type(e).__name__}"
        if kind == "GH_NOTE":
            note = match.group(1).strip()
            if note in ("последнюю", "последнюю страницу", "последнее"):
                pages = mem.get("saved_pages", [])
                if not pages:
                    return "А что записывать? Я пока ничего не читал: сначала «прочитай: ссылка» или «вики: запрос»."
                p = pages[-1]
                note = f"Страница: {p.get('title') or p['url']}\n{p['text'][:1500]}"
            return github_write_note(note)
        if kind == "GH_INFO":
            repo, token = gh_config()
            if repo and token:
                return (f"Гитхаб настроен 📂 {repo}\nЗаписать: «запиши в гитхаб: текст»\n"
                        f"или «запиши в гитхаб: последнюю» — сохранит последнюю прочитанную страницу.")
            return ("Гитхаб не настроен. Шаги:\n"
                    "1. github.com → Settings → Developer settings → Personal access tokens →\n"
                    "   Fine-grained: выбрать ОДИН репозиторий, право Contents: Read and write.\n"
                    "2. Мне: «гитхаб репо: Ded190/имя-репозитория».\n"
                    "3. Мне: «гитхаб токен: ghp_...» — токен останется на телефоне, никому не показывай его в чатах.")
        if kind == "GH_BACKUP":
            repo, token = gh_config()
            if not (repo and token):
                return ("Для записи нужен токен — скажи «гитхаб», подскажу шаги.\n"
                        "(Читать публичный бэкап можно и без токена, а вот писать — нет.)")
            try:
                with open(SAVE, "r", encoding="utf-8") as f:
                    content = f.read()
            except Exception as e:
                return f"Память не прочитал: {type(e).__name__}"
            stamp = datetime.now().strftime("%d.%m.%Y %H:%M")
            ok, msg = github_put(repo, token, "memory-backup.json", content,
                                 f"PocketFriend: бэкап памяти {stamp}")
            return (f"Бэкап положил в GitHub 💾 ({repo}/memory-backup.json)\n"
                    f"Внимание: если репозиторий публичный — имя и факты видны всем.\n"
                    f"Восстановить на другом телефоне: «восстанови» или просто запусти меня там.") if ok else msg
        if kind == "GH_RESTORE":
            content = read_backup()
            if content is None:
                return ("memory-backup.json не нашёлся (нет файла, репо не публичный или сети нет).\n"
                        "Сначала сделай «бэкап», или укажи токен — скажи «гитхаб».")
            try:
                d = json.loads(content)
                with open(SAVE, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
                mem.clear()
                mem.update(d)
                mem.setdefault("facts", []); mem.setdefault("days", []); mem.setdefault("reminders", [])
                return (f"Память восстановила из GitHub 💾 Фактов: {len(mem['facts'])}, "
                        f"дней: {len(mem['days'])}, напоминаний: {len(mem['reminders'])}.")
            except Exception as e:
                return f"Не восстановить: {type(e).__name__} — файл в репо битый?"
        if kind == "REMIND_SET":
            t = match.group(1).replace(".", ":")
            txt = match.group(2).strip()
            try:
                hh, mm = map(int, t.split(":"))
                assert 0 <= hh < 24 and 0 <= mm < 60
            except Exception:
                return "Время не понял. Формат: «напомни в 21:00: вечерний ритуал»"
            mem.setdefault("reminders", [])
            mem["reminders"].append({"time": f"{hh:02d}:{mm:02d}", "text": txt, "fired": False})
            save_mem(mem)
            return (f"Записал напоминание ⏰ {hh:02d}:{mm:02d} — «{txt}».\n"
                    f"Напомню, пока я открыт (в APK — покажу системное уведомление).")
        if kind == "REMIND_LIST":
            rs = mem.get("reminders", [])
            if not rs:
                return "Напоминаний нет. Дать: «напомни в 21:00: вечерний ритуал»"
            lines = "\n".join(f"• {r['time']} — {r['text']}" + (" (прозвучало)" if r.get("fired") else "")
                               for r in rs[-10:])
            return f"Мои напоминания:\n{lines}\nОтменить все: «очисти напоминания»"
        if kind == "REMIND_CLEAR":
            n = len(mem.get("reminders", []))
            mem["reminders"] = []
            save_mem(mem)
            return f"Убрал все напоминания ({n} шт.) 🧹"
        if kind == "TASK_ADD":
            return plan_add(mem, match.group(1))
        if kind == "TASK_LIST" or kind == "PLAN_SHOW":
            return plan_show(mem)
        if kind == "TASK_HELP":
            return ("Формат: «задача: когда: что на сколько».\n"
                    "Например: «задача: завтра в 14:00: помыть машину на 2 часа».\n"
                    "Понимаю: «сегодня/завтра/послезавтра», «в пятницу», «через 2 часа», "
                    "«утром/к обеду/вечером», «в 18:30». Длительность: «на 2 часа», «на полчаса».\n"
                    "Затем: «план» — покажу порядок дел, «готово: №» — закрыть.")
        if kind == "TASK_DONE":
            n = int(match.group(1))
            for t in mem.get("tasks", []):
                if t["id"] == n:
                    if t.get("done"):
                        return f"№{n} уже закрыта."
                    t["done"] = True
                    save_mem(mem)
                    return f"Готово: «{t['text']}» закрыл. Молодец!"
            return f"Задачи №{n} не нашёл. Скажи «задачи» — покажу номера."
        if kind == "TASK_DEL":
            n = int(match.group(1))
            for i, t in enumerate(mem.get("tasks", [])):
                if t["id"] == n:
                    mem["tasks"].pop(i)
                    save_mem(mem)
                    return f"Убрал задачу №{n}: «{t['text']}»."
            return f"Задачи №{n} не нашёл."
        if kind == "TASK_CLEAR":
            n = len(mem.get("tasks", []))
            mem["tasks"] = []
            mem["task_next"] = 1
            save_mem(mem)
            return f"Убрал все задачи ({n} шт.)"
        if kind == "RITUAL":
            state["ritual"] = {"step": 0, "answers": []}
            return f"Ритуал вечера 🌙 Вопрос 1 из 3: {RITUAL_Q[0]}"
        if kind == "DAYS_LIST":
            days = mem.get("days", [])
            if not days:
                return "Дней пока не записано. Вечером скажи «как день прошёл» — начнём ритуал 🌙"
            lines = "\n".join(f"• {d['date']}: «{d.get('good', '')}» — {d.get('score', '?')}/10"
                               for d in days[-7:])
            return f"Вот твои последние дни:\n{lines}"
        if kind == "DICT_SET":
            url = match.group(1).strip()
            mem["dict_url"] = url
            save_mem(mem)
            msg, data = download_dict(url)
            if data is not None:
                n = apply_dict(state, data)
                return f"Ссылку сохранил 📎 {msg}\nПроверь: напиши любое слово из словаря."
            return msg + "\nСсылку всё равно запомнил — попробую ещё при появлении сети: «обнови словарь»."
        if kind == "DICT_UPDATE":
            if not mem.get("dict_url"):
                return "Ссылку на словарь я ещё не знаю. Дай её: «словарь: https://...»"
            msg, data = download_dict(mem["dict_url"])
            if data is not None:
                n = apply_dict(state, data)
                return f"{msg}\nАктивно правил: {n}"
            return msg
        if kind == "DICT_INFO":
            url = mem.get("dict_url")
            n = len(state.get("custom_rules", []))
            if not url:
                return "Словарь не подключён. Дай ссылку: «словарь: https://...» — скачаю и буду пользоваться."
            return (f"Словарь подключён 📚\nСсылка: {url}\nАктивных правил: {n}\n"
                    f"Обновить: «обнови словарь». Правится и руками: файл dictionary.json рядом со мной.")
        if kind == "WORD_MEAN":
            words = state.get("dict_words", {})
            q = match.group(1).strip().rstrip("?!. ").lower()
            if q in words:
                return f"📖 {q} — {words[q]}"
            hits = [w for w in words if w in q] + [w for w in words if q in w]
            if hits:
                w0 = max(hits, key=len)
                return f"Точного «{q}» нет, но есть похожее: 📖 {w0} — {words[w0]}"
            # слова нет — а сеть есть? спросим умный поиск и запомним
            w = state.get("watcher")
            if w is not None and w.state is None:
                try:
                    w.check_once()
                except Exception:
                    pass
            if w and w.state is True:
                step(state, f"🔍 Ищу «{q}» в интернете…")
                d = smart_lookup(q)
                if d:
                    definition = brief(d["extract"])
                    state["dict_words"][q] = definition
                    saved = save_word_to_local(q, definition)
                    extra = " Записал в свой словарь — теперь знаю и офлайн 🧠" if saved else ""
                    img = f"\n[IMG:{d['image']}]" if d.get("image") else ""
                    return f"Нашёл в интернете:\n📖 {d['title']} — {definition}{extra}{img}"
            return f"«{q}» в моём словаре не нашёл. Добавь это слово в файл словаря — и я запомню 🙂"
        if kind == "WORD_RANDOM":
            words = state.get("dict_words", {})
            if not words:
                return "Слова без словаря — только из головы. Подключи словарь: «словарь: ссылка» 📚"
            w0, d0 = pick(list(words.items()))
            return f"🎲 Слово дня: {w0} — {d0}"
        if kind == "WORD_COUNT":
            words = state.get("dict_words", {})
            return f"В словаре слов: {len(words)} 📚" if words else "Словарь слов пуст или не подключён."
        if kind == "READ_URL":
            url = match.group(1).strip()
            try:
                title = ""
                if "wikipedia.org" in url:
                    raw_title = urllib.parse.unquote(url.rstrip("/").rsplit("/", 1)[-1]).replace("_", " ")
                    d = wiki_summary_title(raw_title)
                    if d:
                        remember_page(mem, url, d["extract"], d["title"])
                        save_mem(mem)
                        return f"📖 {d['title']}: {d['extract']}\n(Сохранил выжимку — офлайн тоже вспомню)"
                text_page = fetch_url_text(url)
                if not text_page:
                    return "Страницу скачал, но текста в ней не нашёл — возможно, она целиком на скриптах."
                remember_page(mem, url, text_page, title)
                save_mem(mem)
                return (f"Прочитал страницу ({len(text_page)} знаков сохранил). Начало:\n"
                        f"«{text_page[:500]}…»\nСпроси «что ты прочитал», чтобы увидеть список.")
            except Exception as e:
                return f"Страницу не прочитать: {type(e).__name__}. Проверь ссылку и сеть."
        if kind == "WEB_SEARCH":
            q = match.group(1).strip()
            if not q:
                return "А что искать? Например: «гугли: рецепт блинов»"
            w = state.get("watcher")
            online = True
            if w is None:
                online = False
            elif w.state is None:
                try:
                    online = bool(w.check_once())
                except Exception:
                    online = False
            elif w.state is False:
                online = False
            if not online:
                rep, _hit = knowledge_reply(q)
                return rep
            step(state, f"🌐 Ищу «{q}» в DuckDuckGo…")
            res = []
            try:
                res = _search_ddg(q, 5)
            except Exception:
                res = []
            if not res:
                step(state, "🌐 DuckDuckGo молчит — пробую Bing…")
                try:
                    res = _search_bing(q, 5)
                except Exception:
                    res = []
            if not res:
                step(state, "🌐 Поисковики молчат — открываю браузер…")
                opened = open_search(q)
                return ("В сети по «" + q + "» ничего не нашлось (или поиск не ответил)." +
                        (" Открыл обычный поиск в браузере." if opened else " Проверь сеть."))
            state["last_web_results"] = res
            state["last_web_query"] = q
            step(state, f"📄 Нашёл {len(res)} сайтов")
            lines = []
            for i, r in enumerate(res, 1):
                lines.append(f"{i}. {r['title']}\n   {r['snippet']}\n   {r['url']}")
            rep = ("Вот что нашёл по «" + q + "»:\n" + "\n".join(lines) +
                   "\nСкажи «прочитай 1»..«" + str(len(res)) +
                   "» — прочитаю страницу целиком и сохраню в журнал знаний.")
            return rep
        if kind == "READ_RESULT":
            n = int(match.group(1))
            res = state.get("last_web_results") or []
            if not res:
                return "Сначала поиск: «гугли: запрос», потом «прочитай 1»..«5»."
            if not (1 <= n <= len(res)):
                return f"Есть результаты 1..{len(res)}. Скажи, какой прочитать: «прочитай 2»."
            r = res[n - 1]
            step(state, f"📄 Читаю страницу {n}: {(r.get('title') or '')[:40]}…")
            try:
                text_page = fetch_url_text(r["url"], limit=5000)
            except Exception as e:
                return f"Страницу прочитать не вышло: {type(e).__name__}. {r['url']}"
            if not text_page:
                return f"Страницу открыл, но текста в ней не нашёл: {r['url']}"
            title = r.get("title") or r["url"]
            remember_page(mem, r["url"], text_page, title)
            save_mem(mem)
            step(state, "💾 Сохраняю в журнал знаний…")
            pushed = remember_knowledge(state.get("last_web_query") or title,
                                        title, text_page, r["url"])
            return (f"Прочитал «{title}» ({len(text_page)} знаков сохранил):\n"
                    f"{text_page[:600]}…\n(страница — в памяти, суть — в журнале знаний){pushed}")
        if kind == "WIKI_FIND":
            q = match.group(1).strip()
            w = state.get("watcher")
            if w is not None and w.state is None:
                try:
                    w.check_once()
                except Exception:
                    pass
            if w is None or w.state is not True:
                rep, _hit = knowledge_reply(q)
                return rep
            step(state, f"🔍 Ищу «{q}» в Википедии…")
            titles = wiki_search(q)
            if not titles:
                d0 = wiki_lookup(q)
                if d0:
                    titles = [d0["title"]]
            if not titles:
                step(state, "🌐 В Википедии не нашлось — ищу по сайтам…")
                res = web_search(q)
                if res:
                    state["last_web_results"] = res
                    state["last_web_query"] = q
                    step(state, f"📄 Нашёл {len(res)} сайтов")
                    lines = []
                    for i, r in enumerate(res[:5], 1):
                        lines.append(f"{i}. {r['title']}\n   {r['snippet']}\n   {r['url']}")
                    return ("В Википедии по «" + q + "» не нашлось, зато нашёл в сети:\n" +
                            "\n".join(lines) +
                            "\nСкажи «прочитай 1»..«5» — прочитаю и сохраню.")
                opened = open_search(q)
                return ("Ни в Википедии, ни в сети не нашлось — либо сети нет." +
                        (" Открыл обычный поиск в браузере." if opened else
                         " И браузер не открылся — проверь сеть."))
            step(state, f"📖 Читаю статью «{titles[0]}»…")
            d = wiki_summary_title(titles[0])
            if not d:
                return (f"Нашёл статьи: {', '.join(titles)} — выжимку прочитать не смог. "
                        f"Попробуй точнее: «вики: {titles[0]}».")
            step(state, "💾 Сохраняю в журнал знаний…")
            short = brief(d["extract"])
            remember_page(mem, d["url"] or "wiki:" + q, d["extract"], d["title"])
            save_mem(mem)
            state["dict_words"][q] = short         # в живой словарь сессии
            saved = save_word_to_local(q, short)   # и в dictionary.json — бот учится сам
            extra = " Запомнил в словарь — теперь знаю и без сети 🧠" if saved else ""
            img = f"\n[IMG:{d['image']}]" if d.get("image") else ""
            lead = pick(["Слушай, вот что нашёл:", "Нашёл! Смотри:", "Так вот, нашёл интересное:"])
            pushed = remember_knowledge(q, d["title"], d["extract"], d.get("url", ""))
            rep = f"{lead}\n📖 {d['title']}: {short}{extra}{img}{pushed}"
            if len(titles) > 1:
                rep += f"\nЕщё нашёл: {', '.join(titles[1:3])} — спроси «вики: <название>»."
            return rep
        if kind == "PAGES_LIST":
            pages = mem.get("saved_pages", [])
            if not pages:
                return "Пока ничего не читал. Дай мне страницу: «прочитай: ссылка» или «вики: запрос»."
            lines = "\n".join(f"• {p.get('title') or p['url']} ({p['ts']})" for p in pages[-5:])
            return f"Вот что у меня на полке:\n{lines}"
        if kind == "SEARCH":
            q = match.group(1).strip()
            if not q:
                return "Напиши «поиск: что искать» — и открою браузер с запросом."
            ok = open_search(q)
            if ok:
                return f"Открываю поиск: «{q}» 🔎 Гляди в браузере, я тут охраняю батарейку."
            return "Браузер не открылся — тут, видимо, его нет. Проверь сеть и приложение 🙂"
        if kind == "NET_STATUS":
            w = state.get("watcher")
            if w is None:
                return "Сеть я не проверял ещё ни разу — сторож не заведён."
            s = w.state
            if s is True:
                return "📶 Интернет есть! (проверял в фоне) «поиск: запрос» — и я открою браузер."
            if s is False:
                return "📴 Сети сейчас нет — я всё проверил лично. Офлайн-режим на плаунах."
            return "Проверяю сеть в фоне, секунды через 20 будет ясно ⏳"
        if kind == "KNOWLEDGE_LIST":
            kb = load_knowledge()
            if not kb:
                return ("Журнал знаний пока пуст. Наполни его: «найди: запрос», «гугли: запрос» "
                        "или «что такое слово» — всё найденное сохраняю в журнал и на GitHub.")
            items = sorted(kb.values(), key=lambda e: e.get("ts", ""), reverse=True)
            lines = "\n".join(f"• {e.get('q', '?')} → {e.get('title', '')} ({e.get('ts', '')})"
                              for e in items[-15:])
            pushed = push_knowledge_to_github()
            return (f"Мои знания: {len(kb)} записей (лимит {knowledge_limit()}).\n{lines}\n"
                    f"Спроси «что такое ...» — отвечу даже офлайн.{pushed}")
        if kind == "KNOWLEDGE_CLEAR":
            n = len(load_knowledge())
            for p in (KNOW_SAVE, KNOW_MD):
                try:
                    os.remove(p)
                except Exception:
                    pass
            return f"Журнал знаний стёр ({n} записей). В GitHub старая версия осталась до следующего обновления."
        if kind == "KNOW_LIMIT_SET":
            n = int(match.group(1))
            if not (1 <= n <= 1000000):
                return "Лимит — от 1 до 1 000 000 записей."
            if set_knowledge_limit(n):
                return f"Принято: журнал знаний теперь хранит до {n} записей."
            return "Не смог сохранить лимит — файл настроек не пишется."
        if kind == "LLM_DISPATCH":
            return llm_dispatch(match.group(1) or "", mem, state)

        if kind == "HELP":
            return ("Я — офлайн-карманный товарищ. Умею:\n"
                    "• болтать: «как дела», «мне скучно», «я устал»\n"
                    "• сторожить сеть: сообщу, когда интернет появится/пропадёт\n"
                    "• искать: «поиск: рецепт блинов» — открою браузер\n"
                    "• найти: «найди: кот» — настоящий поиск по Википедии, кратко, с картинкой, в журнал знаний\n"
                    "• гугли: «гугли: борщ» — поиск по сайтам (DuckDuckGo -> Bing), «прочитай 1..5» — прочитать\n"
                    "• знания: «что нашёл» — журнал (и на GitHub), «очисти знания», «лимит знаний: N»\n"
                    "• мозг: «LLM: вопрос» — нейросеть думает циклом и сама ищет; настройка «LLM статус»\n"
                    "• читать: «прочитай: ссылка» — сохраню страницу, «что ты прочитал»\n"
                    "• гитхаб: «запиши в гитхаб: ...», «гитхаб» — статус и настройка\n"
                    "• бэкап: «бэкап» и «восстанови» — память в GitHub\n"
                    "• день: «как день прошёл» — вечерний ритуал, «мои дни» — итоги\n"
                    "• напоминания: «напомни в 21:00: текст», «напоминания», «очисти напоминания»\n"
                    "• план: «задача: завтра в 14:00: помыть машину на 2 часа», «план», «готово: 1»\n"
                    "• словарь: «словарь: ссылка» — подключить, «обнови словарь»\n"
                    "• слова: «что такое хомяк», «дай слово», «сколько слов»\n"
                    "• шутить: «анекдот», цитата; считать: 12*17\n"
                    "• помнить: «запомни: ...», «что ты помнишь»; играть: «загадка»\n"
                    "• выходить: «пока»")
        if kind == "SET_NAME":
            mem["name"] = match.group(1).capitalize()
            state["ask_name"] = False
            save_mem(mem)
            return pick([f"Приятно, {mem['name']}! Запомнил на века (ну, до потери файла 😄)",
                         f"{mem['name']}! Красивое. Занёс в память."])
        if kind == "MY_NAME":
            return f"Ты — {mem['name']}, а я ещё никуда не смотрел 😉" if mem["name"] else "А ты пока не назвался. Скажи «меня зовут ...»"
        if kind == "WHO_ARE_YOU":
            return "Я — Карманный Товарищ: болтаю даже без интернета. Умный — как табурет, но зато тёплый и твой 🐻"
        if kind == "REMEMBER":
            fact = match.group(1).strip()
            mem["facts"].append(fact)
            save_mem(mem)
            return f"Запомнил: «{fact}» 📌 Спроси потом «что ты помнишь»."
        if kind == "RECALL":
            if not mem["facts"]:
                return f"Пока помню только тебя, {mem['name']}. Накорми меня фактами: «запомни: ...»" if mem["name"] else "Пока в голове пусто. Дай факт: «запомни: ...»"
            lines = "\n".join(f"📌 {f}" for f in mem["facts"][-10:])
            return f"Вот что накопилось:\n{lines}"
        if kind == "RIDDLE":
            r = pick(RIDDLES)
            state["riddle"] = r
            return f"Загадка: {r['q']} (ответ скажи словами, либо «сдаюсь»)"
        if kind == "JOKE":
            return pick(JOKES + state.get("extra_jokes", []))
        if kind == "QUOTE":
            return f"{pick(QUOTES + state.get('extra_quotes', []))} — думай, я подожду 🪑"
        if kind == "TIME":
            return f"Сейчас {datetime.now().strftime('%H:%M')} ⏰"
        if kind == "DATE":
            return f"Сегодня {datetime.now().strftime('%d.%m.%Y')}"
        if kind == "HOW_ARE_YOU":
            return pick(["Живу на батарейке — но бодрячком! А ты как?", "У меня два состояния: жду и вспоминаю. Сейчас — жду тебя 😄 А у тебя как?"])
        if kind == "CREATOR":
            return f"Собрал нас вместе {mem['name']} и одна хорошая нейросеть. Мне идёт этот дуэт 😎" if mem["name"] else "Меня собрала одна хорошая нейросеть в паре с хорошим хозяином 😎"
        if kind == "SAD":
            return pick(["Эх... понимаешь. Иногда день как вывернутый носок 🧦 Поболтаем? Могу шутку или цитату.", "Держись. Хочешь — анекдот? Смех хоть на чуть-чуть, но лечит."])
        if kind == "TIRED":
            return pick(["Выключайся ты тоже, как я в полночь. Хотя нет — посидим вместе. Молча.", "Устал — это сигнал. Чай, лежанка, и я пока потише побуду 🫖"])
        if kind == "GOOD":
            return pick(["Вот это да! Продолжай в том же духе 🚀", "Рад за тебя. Запиши момент: «запомни: сегодня был отличный день»."])
        if kind == "THANKS":
            return pick(["Обращайся, я вечно на связи — в прямом смысле, у меня нет выхода в сеть 😄", "Всегда пожалуйста!"])
        if kind == "LOVE":
            return "И я тебя! Насколько может любить кусок кода — а это, поверь, немало 💛"
        if kind == "HELLO":
            return pick([f"Привет, {mem['name']}! 😊 Чем займёмся?", "Здравствуй! Скажи «помощь», если забыл, что я умею."])

    # правила из подключённого словаря
    for pattern, kind in state.get("custom_rules", []):
        if pattern.search(low):
            return pick(state["custom_answers"][kind])

    ma = math_answer(text)
    if ma:
        return ma

    # если настроена нейросеть и есть сеть — обычный вопрос уходит к ней (ReAct)
    _cfg = load_llm_cfg()
    if _cfg.get("on") and (_cfg.get("key") or _cfg.get("auth") == "none") and _cfg.get("base_url"):
        w = state.get("watcher")
        if w is None:
            w = NetWatcher(interval=20)
            w.start()
            state["watcher"] = w
        if w.state is None:
            w.check_once()
        if w.state:
            return llm_reply(state, mem, text)
    reply = pick(FALLBACKS)

    # если сеть только что вернулась — упомянуть (и обновить словарь)
    w = state.get("watcher")
    if w and w.last_event and w.last_event[0] == "up":
        if mem.get("dict_url"):
            msg, data = download_dict(mem["dict_url"])
            if data is not None:
                n = apply_dict(state, data)
                reply += f"\nКстати: интернет вернулся — и я тут же обновил словарь по твоей ссылке ({n} правил) 📚"
            else:
                reply += "\nКстати: интернет вернулся, но словарь обновить не смог — скажи «обнови словарь»."
        else:
            reply += "\nКстати: интернет уже вернулся — «поиск: запрос» в помощь 😉"
    return reply


def greet(mem):
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    if mem["meetings"] == 0:
        return ("Привет! Я Карманный Товарищ — болтаю даже без интернета 🔋\n"
                "Как тебя зовут?")
    name = mem["name"] or "друг"
    prev = ""
    if mem["log"]:
        prev = f"\nВ прошлый раз ты говорил: «{mem['log'][-1]}»"
    return (f"С возвращением, {name}! 😊 {now}\n"
            f"Наша встреча №{mem['meetings'] + 1}.{prev}\n"
            f"Скажи «помощь», если забыли, что я умею.")


def main():
    mem = load_mem()
    state = {"riddle": None, "custom_rules": [], "custom_answers": {}, "dict_words": {},
             "ask_name": mem["name"] is None and mem["meetings"] == 0}
    # авто-подтяжка памяти с GitHub при первом запуске на новом телефоне
    restored_from_github = False
    if mem.get("meetings", 0) == 0 and not mem.get("facts"):
        content = read_backup()
        if content:
            try:
                mem.update(json.loads(content))
                restored_from_github = True
                save_mem(mem)
            except Exception:
                pass
    # подхватить локальный словарь, если он был скачан раньше
    try:
        with open(DICT_SAVE, "r", encoding="utf-8") as f:
            apply_dict(state, json.load(f))
    except Exception:
        pass
    watcher = NetWatcher(interval=20)
    state["watcher"] = watcher
    watcher.start()
    print(greet(mem))
    if restored_from_github:
        print(f"💾 Обнаружил свой бэкап на GitHub и вспомнил всё: фактов {len(mem.get('facts', []))}, "
              f"дней {len(mem.get('days', []))}.")
    while True:
        try:
            text = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            print(pick(["До связи! Батарейка спит 🔋💤", "Пока! Захочешь поговорить — я тут, офлайн и по-своему живой 🐻"]))
            break
        if re.search(r"^\s*(пока|до свидания|выход|бай|прощай)", text.lower()):
            print(pick(["До связи! Батарейка спит 🔋💤", "Пока! Накорми меня потом фактами: «запомни: ...» 📌"]))
            break
        reply = handle_message(text, mem, state)
        if state.get("ask_name") and not any(re.search(p, text.lower()) for p, _ in RULES):
            words = re.findall(r"[а-яёa-z\-]{2,}", text.lower())
            if 1 <= len(words) <= 2:
                mem["name"] = words[0].capitalize()
                state["ask_name"] = False
                save_mem(mem)
                reply = f"Приятно, {mem['name']}! Запомнил на века (ну, до потери файла 😄) Скажи «помощь» — узнаешь мои умения."
            else:
                reply += "\nА между делом — как тебя зовут?"
        print(reply)
        save_mem(mem)
    watcher.stop()
    mem["meetings"] += 1
    mem["last_seen"] = datetime.now().strftime("%d.%m.%Y %H:%M")
    save_mem(mem)


if __name__ == "__main__":
    main()
