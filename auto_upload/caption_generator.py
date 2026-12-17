import logging
import random
import re
import unicodedata

logger = logging.getLogger(__name__)

IG_CAPTION_LIMIT = 2200
IG_FEED_WINDOW = 125
IG_HASHTAG_LIMIT = 5
IG_SHORT_FORM_PLATFORMS = ("instagram", "youtube", "tiktok")
IG_FILLER_TAGS = {
    "viral", "fyp", "explore", "explorepage", "foryou", "foryoupage",
    "trending", "instagood", "love", "follow", "like4like", "reels",
    "reelsinstagram", "viralreels", "instadaily",
}
_INVISIBLE_DELETE = {0x200B, 0x2060, 0xFEFF, 0x00AD, 0x180E}
_INVISIBLE_SPACE = {0x00A0, 0x202F, 0x2009, 0x2007}
_TAG_CHAR_START, _TAG_CHAR_END = 0xE0000, 0xE007F
_IG_SLOP_RE = (
    (re.compile(r"(?i)\bstop scrolling\b"), ""),
    (re.compile(r"(?i)\bin today'?s video\b"), ""),
    (re.compile(r"(?i)\bfollow for more\b"), ""),
    (re.compile(r"(?i)\btag someone who needs this\b"), ""),
    (re.compile(r"(?i)\bthe algorithm loves\b"), ""),
    (re.compile(r"(?i)\brun don'?t walk\b"), ""),
)
_URL_RE = re.compile(r"https?://\S+|www\.\S+")

CAPTION_TEMPLATES = {
    "en": [
        "✨ {title} — {description}",
        "Discover the beauty of {title}. ✨ {description}",
        "Elevate your style with {title}. {description}",
        "Stunning {title} just arrived! {description}",
        "Make a statement with {title}. {description}",
    ],
    "th": [
        "✨ {title} — {description}",
        "ค้นพบความงามของ {title} ✨",
        "ยกระดับสไตล์ของคุณด้วย {title}",
        "{title} สุด stunning มาใหม่!",
        "สร้างความโดดเด่นด้วย {title}",
    ],
    "my": [
        "✨ {title} — {description}",
        "{title} လှပမှုကိုရှာဖွေပါ ✨",
        "{title} ဖြင့်သင့်စတိုင်ကိုမြှင့်တင်ပါ",
        "{title} အသစ်ရောက်ရှိပြီ",
        "{title} ဖြင့်ထူးခြားမှုကိုဖန်တီးပါ",
    ],
    "tl": [
        "✨ {title} — {description}",
        "Tuklasin ang kagandahan ng {title}. ✨ {description}",
        "Iangat ang iyong estilo sa {title}. {description}",
        "Bago sa koleksyon namin: {title}. {description}",
        "Gumawa ng pahayag gamit ang {title}. {description}",
    ],
    "zh": [
        "✨ {title} — {description}",
        "发现 {title} 之美 ✨",
        "用 {title} 提升您的风格",
        "{title} 新品到店！{description}",
        "让 {title} 成为您的点睛之笔",
    ],
    "zh-hant": [
        "✨ {title} — 雋永優雅，綻放獨特光芒。",
        "探索 {title} 的迷人美態。✨",
        "以 {title} 提升您的優雅品味。",
        "全新登場：{title}。一件令人矚目的珠寶。",
        "讓 {title} 為每個珍貴時刻增添光彩。",
    ],
    "ru": [
        "✨ {title} — {description}",
        "Откройте для себя красоту {title} ✨",
        "Поднимите свой стиль с {title}",
        "{title} уже в наличии! {description}",
        "Создайте образ с {title}",
    ],
    "ja": [
        "✨ {title} — {description}",
        "{title} の美しさをご覧ください ✨",
        "{title} でスタイルを格上げ",
        "{title} 新入荷！{description}",
        "{title} で印象的なスタイルに",
    ],
    "ko": [
        "✨ {title} — {description}",
        "{title}의 아름다움을 발견하세요 ✨",
        "{title}로 스타일을 업그레이드하세요",
        "{title} 새로 입고되었습니다! {description}",
        "{title}로 특별한 스타일을 연출하세요",
    ],
    "el": [
        "✨ {title} — διαχρονική κομψότητα και μοναδική λάμψη.",
        "Ανακαλύψτε την ομορφιά του {title}. ✨",
        "Αναδείξτε το στυλ σας με το {title}.",
        "Νέα άφιξη: {title}. Ένα κόσμημα που ξεχωρίζει.",
        "Κάντε κάθε στιγμή ξεχωριστή με το {title}.",
    ],
    "tr": [
        "{title} \u2014 zamans\u0131z \u015f\u0131kl\u0131k ve e\u015fsiz bir \u0131\u015f\u0131lt\u0131.",
        "{title} g\u00fczelli\u011fini ke\u015ffedin.",
        "Tarz\u0131n\u0131z\u0131 {title} ile \u00f6ne \u00e7\u0131kar\u0131n.",
        "Yeni gelen: {title}. Fark yaratan bir m\u00fccevher.",
        "Her an\u0131 {title} ile \u00f6zel k\u0131l\u0131n.",
    ],
    "lb": [
        "✨ {title} — أناقة خالدة ولمعان فريد.",
        "اكتشفوا جمال {title}. ✨",
        "خلّوا ستايلكم يبرز مع {title}.",
        "وصل حديثاً: {title}. مجوهرات بتميّز خاص.",
        "خلّوا كل لحظة مميزة مع {title}.",
    ],
    "cs": [
        "✨ {title} — nadčasová elegance a jedinečný lesk.",
        "Objevte krásu {title}. ✨",
        "Podtrhněte svůj styl s {title}.",
        "Novinka: {title}. Šperk, který vynikne.",
        "Udělejte z každého okamžiku něco výjimečného s {title}.",
    ],
    "sv": [
        "{title} — tidlös elegans och unik lyster.",
        "Upptäck skönheten i {title}.",
        "Lyft din stil med {title}.",
        "Nyhet: {title}. Ett smycke som syns.",
        "Gör varje ögonblick speciellt med {title}.",
    ],
    "de": [
        "{title} — zeitlose Eleganz und einzigartiger Glanz.",
        "Entdecken Sie die Schönheit von {title}.",
        "Unterstreichen Sie Ihren Stil mit {title}.",
        "Neu eingetroffen: {title}. Ein Schmuckstück, das auffällt.",
        "Machen Sie jeden Moment besonders mit {title}.",
    ],
    "pl": [
        "{title} — ponadczasowa elegancja i wyjątkowy blask.",
        "Odkryj piękno {title}.",
        "Podkreśl swój styl z {title}.",
        "Nowość: {title}. Biżuteria, która się wyróżnia.",
        "Uczyń każdą chwilę wyjątkową z {title}.",
    ],
    "da": [
        "{title} — tidløs elegance og unik glans.",
        "Opdag skønheden i {title}.",
        "Løft din stil med {title}.",
        "Nyhed: {title}. Et smykke, der skiller sig ud.",
        "Gør hvert øjeblik specielt med {title}.",
    ],
    "fr": [
        "{title} — élégance intemporelle et éclat unique.",
        "Découvrez la beauté de {title}.",
        "Sublimez votre style avec {title}.",
        "Nouveauté : {title}. Un bijou qui se distingue.",
        "Rendez chaque instant unique avec {title}.",
    ],
    "it": [
        "{title} — eleganza senza tempo e un bagliore unico.",
        "Scopri la bellezza di {title}.",
        "Esalti il tuo stile con {title}.",
        "Novità: {title}. Un gioiello che si distingue.",
        "Rendi ogni momento speciale con {title}.",
    ],
    "es": [
        "{title} — elegancia atemporal y un brillo único.",
        "Descubre la belleza de {title}.",
        "Realza tu estilo con {title}.",
        "Novedad: {title}. Una joya que destaca.",
        "Haz especial cada momento con {title}.",
    ],
    "ar": [
        "{title} — أناقة خالدة ولمعان فريد.",
        "اكتشفوا جمال {title}.",
        "أبرزوا أسلوبكم مع {title}.",
        "وصل حديثاً: {title}. مجوهرات تتميز.",
        "اجعلوا كل لحظة مميزة مع {title}.",
    ],
    "ur": [
        "{title} — لازوال نفاست اور منفرد چمک۔",
        "{title} کی خوبصورتی دریافت کریں۔ ✨",
        "اپنے انداز کو {title} کے ساتھ نمایاں بنائیں۔",
        "نئی آمد: {title}۔ ایک منفرد زیور۔",
        "ہر لمحے کو {title} کے ساتھ خاص بنائیں۔",
    ],
    "he": [
        "{title} — אלגנטיות על-זמנית וברק ייחודי.",
        "גלו את היופי של {title}.",
        "הדגישו את הסגנון שלכם עם {title}.",
        "חדש: {title}. תכשיט שעומד בפני עצמו.",
        "הפכו כל רגע למיוחד עם {title}.",
    ],
    "vi": [
        "{title} — vẻ thanh lịch vượt thời gian và vẻ đẹp riêng.",
        "Khám phá vẻ đẹp của {title}.",
        "Tỏa sáng phong cách của bạn với {title}.",
        "Hàng mới: {title}. Món trang sức nổi bật.",
        "Làm mọi khoảnh khắc đặc biệt hơn với {title}.",
    ],
    "id": [
        "{title} — keanggunan abadi dan kilau yang unik.",
        "Temukan keindahan {title}.",
        "Tingkatkan gaya Anda dengan {title}.",
        "Baru tiba: {title}. Perhiasan yang menonjol.",
        "Jadikan setiap momen istimewa dengan {title}.",
    ],
    "fil": [
        "{title} — walang kupas na eleganya at natatanging kislap.",
        "Tuklasin ang kagandahan ng {title}.",
        "Iangat ang iyong estilo sa {title}.",
        "Bago sa koleksyon: {title}. Alahas na namumukod-tangi.",
        "Gawing espesyal ang bawat sandali sa {title}.",
    ],
}

HASHTAG_TEMPLATES = {
    "en": ["#ColourDiam", "#FineJewelry", "#Luxury", "#Diamond", "#Elegance"],
    "th": ["#ColourDiam", "#เครื่องประดับ", "#แหวนเพชร", "#ของขวัญ", "#สวยเก๋"],
    "my": ["#ColourDiam", "#လက်ဝတ်ရတနာ", "#စိန်", "#ဇိမ်ခံ", "#လက်ဆောင်"],
    "tl": ["#ColourDiam", "#Alahas", "#Diamante", "#Marangya", "#Regalo"],
    "zh": ["#ColourDiam", "#钻石", "#奢华", "#珠宝", "#礼物"],
    "zh-hant": ["#ColourDiam", "#鑽石", "#高級珠寶", "#珠寶", "#香港"],
    "ru": ["#ColourDiam", "#ювелирныеизделия", "#бриллианты", "#роскошь", "#подарок"],
    "ja": ["#ColourDiam", "#ジュエリー", "#ダイヤモンド", "#ラグジュアリー", "#ギフト"],
    "ko": ["#ColourDiam", "#주얼리", "#다이아몬드", "#럭셔리", "#선물"],
    "el": ["#ColourDiam", "#Διαμάντια", "#Κοσμήματα", "#ΠολυτελήΚοσμήματα", "#Κομψότητα"],
    "tr": ["#ColourDiam", "#Elmas", "#Mücevher", "#LüksMücevher", "#Pırlanta"],
    "lb": ["#ColourDiam", "#ألماس", "#مجوهرات", "#مجوهرات_فاخرة", "#لبنان"],
    "cs": ["#ColourDiam", "#Diamanty", "#Šperky", "#LuxusníŠperky", "#Elegantní"],
    "sv": ["#ColourDiam", "#Diamanter", "#Smycken", "#Lyxsmycken", "#Sverige"],
    "de": ["#ColourDiam", "#Diamanten", "#Schmuck", "#Luxusschmuck", "#Deutschland"],
    "pl": ["#ColourDiam", "#Diamenty", "#Biżuteria", "#BiżuteriaLuksusowa", "#Polska"],
    "da": ["#ColourDiam", "#Diamanter", "#Smykker", "#Luksussmykker", "#Danmark"],
    "fr": ["#ColourDiam", "#Diamants", "#Bijoux", "#HauteJoaillerie", "#France"],
    "it": ["#ColourDiam", "#Diamanti", "#Gioielli", "#AltaGioielleria", "#Italia"],
    "es": ["#ColourDiam", "#Diamantes", "#Joyas", "#AltaJoyería", "#España"],
    "ar": ["#ColourDiam", "#ألماس", "#مجوهرات", "#مجوهرات_فاخرة", "#خليج"],
    "ur": ["#ColourDiam", "#ہیرے", "#زیورات", "#لگژری_زیورات", "#پاکستان"],
    "he": ["#ColourDiam", "#יהלומים", "#תכשיטים", "#תכשיטי_יוקרה", "#ישראל"],
    "vi": ["#ColourDiam", "#KimCương", "#TrangSức", "#TrangSứcCaoCấp", "#ViệtNam"],
    "id": ["#ColourDiam", "#Berlian", "#Perhiasan", "#PerhiasanMewah", "#Indonesia"],
    "fil": ["#ColourDiam", "#Brilyante", "#Alahas", "#MarangyangAlahas", "#Pilipinas"],
}

PAGE_LANG_MAP = {
    "colour diam ph": "tl",
    "colour diam philippines": "tl",
    "color diam philippines": "tl",
    "colour diam myanmar": "my",
    "color diam myanmar": "my",
    "colordiamonds": "en",
    "colour diam bangkok": "th",
    "colour diam thailand": "th",
    "colour diam china": "zh",
    "colour diam russia": "ru",
    "colour diam japan": "ja",
    "colour diam japanese": "ja",
    "color diam japan": "ja",
    "color diam japanese": "ja",
    "colour diam korea": "ko",
    "colour diam korean": "ko",
    "color diam korea": "ko",
    "color diam korean": "ko",
    "colour diam taiwan": "zh",
    "colour diam hong kong": "zh-hant",
    "colour diam hk": "zh-hant",
    "colourdiamhk": "zh-hant",
    "colour diam israel": "he",
    "israel": "he",
    "hebrew": "he",
    "colour diam spain": "es",
    "colour diam greece": "el",
    "colour diam turkey": "tr",
    "colour diam lebanon": "lb",
    "colour diam czech": "cs",
    "colour diam czechia": "cs",
    "colour diam sweden": "sv",
    "colour diam germany": "de",
    "colour diam poland": "pl",
    "colour diam denmark": "da",
    "colour diam singapore": "en",
    "colour diam france": "fr",
    "colour diam italy": "it",
    "colour diam vietnam": "vi",
    "colour diam indonesia": "id",
    "colour diam pakistan": "ur",
    "colour diam arabic": "ar",
    "trending jewel": "en",
    "colour diam limited": "en",
    "colour diam": "en",
    "nfcd": "en",
}


def get_lang(page_name):
    key = page_name.strip().lower()
    if key in PAGE_LANG_MAP:
        return PAGE_LANG_MAP[key]
    for name in sorted(PAGE_LANG_MAP, key=len, reverse=True):
        if name in key:
            lang = PAGE_LANG_MAP[name]
            return lang
    return "en"


def generate_caption(product_info, page_name="", language=""):
    value = str(language or "").strip().lower()
    lang = "zh-hant" if value in {"zh-hk", "zh-tw", "zh-mo", "zh-hant"} else value.split("-")[0]
    lang = lang or get_lang(page_name)
    title = str(product_info.get("title") or "").strip() or "Diamond Jewelry"
    description = str(product_info.get("description") or "").strip()
    if description == title:
        description = ""
    templates = CAPTION_TEMPLATES.get(lang, CAPTION_TEMPLATES["en"])
    template = random.choice(templates)
    return humanize_caption(
        template.format(title=title[:80], description=description[:100]).strip(),
        lang,
    )


def generate_hashtags(product_info, page_name="", language="", limit=None):
    value = str(language or "").strip().lower()
    lang = "zh-hant" if value in {"zh-hk", "zh-tw", "zh-mo", "zh-hant"} else value.split("-")[0]
    lang = lang or get_lang(page_name)
    base_tags = list(HASHTAG_TEMPLATES.get(lang, HASHTAG_TEMPLATES["en"]))
    extra = []
    seen = {tag.casefold() for tag in base_tags}
    for kw in product_info.get("keywords", [])[:8]:
        text = str(kw or "").strip().lstrip("#")
        if not text or (" " in text and len(text) > 20):
            continue
        clean = "".join(ch for ch in text.replace("-", "") if ch.isalnum())
        if not clean:
            continue
        tag = f"#{clean}"
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        extra.append(tag)
    selected = base_tags[:3] + extra[:6]
    if limit is not None:
        selected = []
        seen_out = set()
        for tag in extra + base_tags:
            key = tag.casefold()
            if key in seen_out:
                continue
            seen_out.add(key)
            selected.append(tag)
            if len(selected) >= max(1, int(limit)):
                break
    return " ".join(selected)


def hashtag_limit(platform=""):
    if str(platform or "").strip().lower() in IG_SHORT_FORM_PLATFORMS:
        return IG_HASHTAG_LIMIT
    return 10


def _protect_urls(text):
    found = []

    def stash(match):
        found.append(match.group(0))
        return f"\x00URL{len(found) - 1}\x00"

    return _URL_RE.sub(stash, str(text or "")), found


def _restore_urls(text, found):
    for index, url in enumerate(found):
        text = text.replace(f"\x00URL{index}\x00", url)
    return text


def humanize_caption(text, language="en"):
    raw = str(text or "")
    if not raw:
        return ""
    protected, urls = _protect_urls(raw)
    cleaned = []
    for char in protected:
        code = ord(char)
        if code in _INVISIBLE_DELETE or _TAG_CHAR_START <= code <= _TAG_CHAR_END:
            continue
        if code in _INVISIBLE_SPACE:
            cleaned.append(" ")
            continue
        if unicodedata.category(char) == "Cf" and code not in (
            0x200C, 0x200D, 0x200E, 0x200F, 0x061C,
        ):
            continue
        cleaned.append(char)
    text = "".join(cleaned)
    text = re.sub(r"\s*—\s*", ", ", text)
    text = re.sub(r"\s*–\s*(?=\d)", "-", text)
    text = re.sub(r"\s+–\s+", ", ", text)
    text = text.replace("–", "-")
    text = (
        text.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u2026", "...")
    )
    lang = str(language or "en").split("-")[0].lower()
    if lang in ("", "en"):
        for pattern, replacement in _IG_SLOP_RE:
            text = pattern.sub(replacement, text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r",\s*([,.;:!?])", r"\1", text)
    return _restore_urls(text, urls).strip()


def _split_hashtags(caption):
    text = str(caption or "").strip()
    tags = re.findall(r"(?:^|\s)(#[^\s#]+)", text)
    body = re.sub(r"(?:^|\s)#[^\s#]+", "", text)
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body, tags


def _shorten_first_line(body, limit=IG_FEED_WINDOW):
    text = str(body or "").strip()
    if not text:
        return ""
    lines = text.split("\n", 1)
    first = lines[0].strip()
    rest = lines[1] if len(lines) > 1 else ""
    if len(first) <= limit:
        return text
    cut = first.rfind(" ", 0, limit)
    if cut < 40:
        cut = limit
    head = first[:cut].rstrip()
    tail = first[cut:].lstrip()
    parts = [part for part in (head, tail, rest) if part]
    return "\n".join(parts).strip()


def finish_caption(caption, platform="", language="en"):
    platform = str(platform or "").strip().lower()
    text = humanize_caption(caption, language)
    if platform not in IG_SHORT_FORM_PLATFORMS:
        return text
    body, tags = _split_hashtags(text)
    kept = []
    seen = set()
    for tag in tags:
        token = tag.lstrip("#")
        key = token.casefold()
        if not token or key in seen or key in IG_FILLER_TAGS:
            continue
        seen.add(key)
        kept.append("#" + token)
        if len(kept) >= IG_HASHTAG_LIMIT:
            break
    body = _shorten_first_line(body)
    if len(body) > IG_CAPTION_LIMIT:
        body = body[:IG_CAPTION_LIMIT].rstrip()
    if kept:
        return f"{body}\n\n{' '.join(kept)}" if body else " ".join(kept)
    return body
