import asyncio
import json
import os
import random
import re
import time
import urllib.request
from collections import deque
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from TikTokLive import TikTokLiveClient
from TikTokLive.events import CommentEvent, ConnectEvent, GiftEvent

try:
    import edge_tts
except Exception:
    edge_tts = None

load_dotenv()

ACTIVE_USERNAME = os.getenv("TIKTOK_USERNAME", "nova_scrolls").strip().lstrip("@")
if os.path.isfile("tiktok_username.txt"):
    try:
        saved = open("tiktok_username.txt", "r", encoding="utf-8").read().strip().lstrip("@")
        if saved:
            ACTIVE_USERNAME = saved
    except Exception:
        pass

GEN_API_KEY = os.getenv("GEN_API_KEY", "").strip()
GEN_URL = os.getenv("GEN_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
GEN_ENGINE = os.getenv("GEN_ENGINE", "llama-3.1-8b-instant").strip()
GEN_TIMEOUT = 7.0

GIFT_TIERS = {
    "rose": "blue", "tiktok": "blue", "finger heart": "blue", "ice cream": "blue",
    "banana": "purple", "hot pepper": "purple", "pepper": "purple", "chili": "purple",
    "hand hearts": "purple", "perfume": "purple",
    "donut": "gold", "little crown": "gold", "crown": "gold", "heart": "gold",
    "love you": "gold", "hugs": "gold", "kisses": "gold",
    "galaxy": "legend", "universe": "legend", "lion": "legend",
    "sports car": "legend", "friendship necklace": "legend",
}

GIFT_ICONS = {
    "rose": "🌹", "tiktok": "🎵", "finger heart": "🫰", "ice cream": "🍦",
    "banana": "🍌", "hot pepper": "🌶️", "pepper": "🌶️", "chili": "🌶️",
    "hand hearts": "🫶", "perfume": "🧴",
    "donut": "🍩", "little crown": "👑", "crown": "👑", "heart": "💖",
    "love you": "💘", "hugs": "🤗", "kisses": "💋",
    "galaxy": "🌌", "universe": "🌠", "lion": "🦁",
    "sports car": "🏎️", "friendship necklace": "📿",
}

GIFT_DIAMONDS = {
    "rose": 1, "tiktok": 1, "finger heart": 5, "banana": 10,
    "donut": 30, "little crown": 50, "hot pepper": 15, "pepper": 15,
    "ice cream": 10, "hand hearts": 10, "heart": 20, "galaxy": 1000,
    "lion": 500, "sports car": 700, "universe": 5000,
}

ZODIAC_SYMBOLS = {
    "الحمل": "♈", "الثور": "♉", "الجوزاء": "♊", "السرطان": "♋",
    "الأسد": "♌", "العذراء": "♍", "الميزان": "♎", "العقرب": "♏",
    "القوس": "♐", "الجدي": "♑", "الدلو": "♒", "الحوت": "♓",
}

ZODIAC_ALIASES = {
    "الحمل": ["برج الحمل", "الحمل", "اريز", "aries"],
    "الثور": ["برج الثور", "الثور", "توروس", "taurus"],
    "الجوزاء": ["برج الجوزاء", "الجوزاء", "جيميني", "gemini"],
    "السرطان": ["برج السرطان", "السرطان", "كانسر", "cancer"],
    "الأسد": ["برج الأسد", "الأسد", "ليو", "leo"],
    "العذراء": ["برج العذراء", "العذراء", "فيرجو", "virgo"],
    "الميزان": ["برج الميزان", "الميزان", "ليبرا", "libra"],
    "العقرب": ["برج العقرب", "العقرب", "سكوربيو", "scorpio"],
    "القوس": ["برج القوس", "القوس", "ساجيتاريوس", "sagittarius"],
    "الجدي": ["برج الجدي", "الجدي", "كابريكورن", "capricorn"],
    "الدلو": ["برج الدلو", "الدلو", "اكواريوس", "aquarius"],
    "الحوت": ["برج الحوت", "الحوت", "بيسيس", "pisces"],
}

ARABIC_MONTHS = {
    "يناير": 1, "كانون الثاني": 1, "january": 1,
    "فبراير": 2, "شباط": 2, "february": 2,
    "مارس": 3, "آذار": 3, "اذار": 3, "march": 3,
    "أبريل": 4, "ابريل": 4, "نيسان": 4, "april": 4,
    "مايو": 5, "أيار": 5, "ايار": 5, "may": 5,
    "يونيو": 6, "حزيران": 6, "june": 6,
    "يوليو": 7, "تموز": 7, "july": 7,
    "أغسطس": 8, "اغسطس": 8, "آب": 8, "اب": 8, "august": 8,
    "سبتمبر": 9, "أيلول": 9, "ايلول": 9, "september": 9,
    "أكتوبر": 10, "اكتوبر": 10, "تشرين الأول": 10, "تشرين الاول": 10, "october": 10,
    "نوفمبر": 11, "تشرين الثاني": 11, "november": 11,
    "ديسمبر": 12, "كانون الأول": 12, "كانون الاول": 12, "december": 12,
}

ZODIAC_FORTUNES = {
    "blue": {
        "الحمل": ["نار الحمل تشتعل اليوم بطاقة تجذب الفرص، وخطوة جسورة واحدة تفتح باباً كان يبدو مغلقاً.", "رسالة أو فرصة قريبة تنتظر قراراً واثقاً منك، فلا تتردد."],
        "الثور": ["ثبات الثور يمنحك أرضاً صلبة اليوم، وما تبنيه بهدوء يستحق أن تعتني به.", "يوم هادئ لصالحك، والروتين والانتظام كنزك الخفي."],
        "الجوزاء": ["كلمة أو لقاء عابر اليوم يفتح لك باباً لم تكن تحسب له حساباً.", "ذهنك السريع يلتقط إشارات دقيقة، فاستمع أكثر مما تتحدث."],
        "السرطان": ["حدسك اليوم يقرأ ما وراء الكلمات، فامنحه مساحة أوسع من المعتاد.", "بيت أو شخص قريب يحمل لك خبراً يريح قلبك."],
        "الأسد": ["هيبتك اليوم تفتح لك أبواباً دون أن تتكلم، فاستثمر حضورك الهادئ.", "فرصة تنتظر مبادرتك، والوقت مناسب لإعلان خطوة واضحة."],
        "العذراء": ["تفصيل صغير كان يشغلك اليوم يبدأ بفقدان ثقله مع أول خطوة واضحة.", "عقلك المنظم يضع خطتك القادمة بدقة، فلا تتردد."],
        "الميزان": ["توازنك الداخلي اليوم يجذب لك قرارات صحيحة وأشخاصاً صادقين.", "الجميل الذي تؤجله اليوم ينتظر إشارة منك."],
        "العقرب": ["غموض اليوم في صالحك؛ ما يظهر لك من بعيد يصبح واضحاً قريباً.", "حدسك يقرأ النوايا، فاستمع أكثر ولا تسرع بالحكم."],
        "القوس": ["طريق جديد أو تغيير بسيط يجلب لك حظاً أنقى مما تتوقع.", "تفاؤلك اليوم هو بوصلة صحيحة، فسِر بثقة."],
        "الجدي": ["ما تعبت عليه الفترة الماضية يبدأ بإعطاء ثماره علناً.", "خطوة عملية واحدة اليوم تختصر عليك أشهراً من التردد."],
        "الدلو": ["فكرة مبتكرة تخطر ببالك اليوم تستحق أن تُكتب على ورق فوراً.", "استقلالك بحكمتك اليوم يفتح لك باباً مغلقاً."],
        "الحوت": ["حدسك وحلمك الصغير اليوم يحملان إشارة حقيقية، فاسمعها بهدوء.", "لطفك اليوم يعود إليك من مكان لم تتوقعه."],
    },
    "purple": {
        "الحمل": ["طاقتك مرتفعة لكن جسدك يطلب تفريغاً آمناً؛ حركة قصيرة اليوم تكفي.", "اهدئ من اندفاعك، وامنح نفسك عشر دقائق صمت."],
        "الثور": ["جسدك يطلب راحة مدروسة لا توقفاً كاملاً، فاستثمر الاسترخاء بهدوء.", "أفضل وقت للراحة والاسترخاء مساء اليوم."],
        "الجوزاء": ["عقلك السريع يشتت طاقتك، فاجمع انتباهك في هدف واحد.", "قلل الكافيين بعد العصر واسترح من الشاشات."],
        "السرطان": ["قلبك يحتاج طمأنينة اليوم؛ تحدث مع شخص تثق به، فالراحة النفسية أولوية.", "ماؤك يهدئك، فاشرب أكثر وخفف عن كتفيك."],
        "الأسد": ["طاقتك الملكية مرتفعة لكنك تنفق منها أكثر مما تستعيد.", "افتح نافذة وخذ أنفاساً عميقة، فجسدك يتجاوب مع الهدوء."],
        "العذراء": ["عقلك المنظم ينهك جسدك، فامنح نفسك راحة حقيقية لا مجرد توقف.", "تمدد قليلاً وامشِ، فجسدك يطلب حركة خفيفة."],
        "الميزان": ["توازنك الداخلي اليوم مرتبط بحالتك الجسدية، فاعتنِ بجسمك.", "خصّص عشر دقائق لصمت عميق بلا هاتف."],
        "العقرب": ["طاقتك مركّزة لكنها تحتاج تفريغاً هادئاً؛ استرخاء بسيط كافٍ.", "قلل السهر واستعد طاقتك الليلة."],
        "القوس": ["طاقتك مرتفعة لكنها موزعة؛ ركّز على هدف واحد واضح.", "حركة في الهواء الطلق اليوم تجددك."],
        "الجدي": ["انضباطك اليوم يقودك للنجاح، لكن جسدك يطلب راحة متعمدة.", "ارفع وتيرة العناية بنفسك، فالراحة استثمار لا رفاهية."],
        "الدلو": ["عقلك المبتكر يحتاج مساحة صافية، فقلل الضجيج الذهني.", "افتح نافذة وخذ أنفاساً عميقة، فجسدك يدعم أفكارك."],
        "الحوت": ["قلبك يتجاوب مع الهدوء، فامنح نفسك لحظات تأمل.", "الماء والصمت دواؤك اليوم."],
    },
    "gold": {
        "الحمل": ["قلبك يميل نحو صدق واضح اليوم، ولا تخف من خطوة عاطفية جسورة.", "النصيب مع الشجعان، ومبادرتك اليوم تفتح باباً للاستقرار."],
        "الثور": ["استقرار مالي أو مهني قادم، وما زرعته بصبر أثمر عن قريب.", "في العاطفة، الصدق البسيط أفضل من محاولات إرضاء متعبة."],
        "الجوزاء": ["حديث صادق اليوم يفتح باباً مغلقاً منذ مدة، فلا تخف من قول ما تشعر به.", "فرصة مهنية أو مالية قريبة تحتاج تجهيزاً لا تردداً."],
        "السرطان": ["نصيبك يميل لمن يشبه طموحك وهدوءك، فلا تستعجل فالوقت معك.", "الوضوح العاطفي اليوم يختصر عليك أشهراً من الغموض."],
        "الأسد": ["بوابة قريبة تُفتح لاختيار كنت تنتظره، ووقتك الآن مناسب.", "في العمل، الظهور بصدق واضح أفضل من محاولات إرضاء متعبة."],
        "العذراء": ["خطوة مهنية أو مالية تأخذ وضعها الصحيح قريباً، فراجع أوراقك وجهز نفسك.", "الانضباط اليوم ثمن مستقبل مستقر."],
        "الميزان": ["فرصة تنتظر إشارة منك، والمبادرة الهادئة أفضل من الانتظار الطويل.", "الاستقرار العاطفي والمادي قادم، فلا تستعجل النتيجة."],
        "العقرب": ["خطوة كنت تتجنبها أصبحت أكثر أماناً، فافتح لها باباً.", "نصيبك في لحظة صراحة، لا في صمت طويل."],
        "القوس": ["تغيير مكان أو مسار جديد يحمل لك حظاً أنقى مما كنت تتوقع.", "فرصة بعيدة تبدو الآن أقرب من أي وقت."],
        "الجدي": ["خطوة مهنية أو مالية تأخذ وضعها الصحيح، فراجع أوراقك بعناية.", "استقرار قادم يبدأ بترتيب صغير في أوراقك المالية."],
        "الدلو": ["طريقك يلتقي بفرصة كانت تبدو بعيدة، واللقاء القريب يحمل مفتاحاً مهماً.", "نصيبك في ابتكار طريقك الخاص لا في تقليد غيرك."],
        "الحوت": ["حديث صادق يفتح باباً عاطفياً أو مهنياً كان مغلقاً.", "نصيبك قريب، لكنه يحتاج خطوة واحدة واضحة منك."],
    },
    "legend": {
        "الحمل": [
            "يا حمل، أنت من مواليد النار الأولى، حملت فيك شجاعة من يبدأ دائماً من الصفر. الكشف الملكي يقول إن مرحلة جديدة تنتظرك بعد كل ما مررت به؛ مسارك يميل للصعود لا للتراجع، وما بنيته بصبر بدأ يظهر علناً. لا تستعجل إعلان خطواتك، وثبّت رؤيتك الكبيرة وتجاهل المشتتات الصغيرة، فالقرار المصيري القادم سيعيد رسم ملامح سنواتك المقبلة.",
            "يا حمل، طالعك الملكي يكشف أنك على وشك تجاوز مرحلة كنت تظنها نهائية؛ الأبواب التي أُغلقت في وجهك سابقاً تفتح اليوم من جهة أخرى. خطوة كنت تؤجلها أصبحت أكثر أماناً مما تتصور، والوقت مناسب لاتخاذها بثقة. حافظ على اتزانك، فالقوة الحقيقية في ضبط الإيقاع لا في الاندفاع، وثمار صبرك تظهر علناً عما قريب.",
        ],
        "الثور": [
            "يا ثور، أنت من مواليد الأرض الصلبة، حملت فيك صبر من يبني الأمور بثبات. الكشف الملكي يقول إن ما زرعته بصمت في سنواتك الماضية يخرج الآن إلى العلن؛ استقرارك القادم ليس مجرد تحسن، بل مرحلة جديدة تفتح لك أبواباً كانت مغلقة. مفترق طرق مهم يلوح بالأفق، واختيارك القادم يعيد ترتيب أولويات حياتك من جذورها.",
            "يا ثور، طالعك الملكي يكشف أن مرحلة الثبات التي تعيشها اليوم هي مقدمة لقفزة كبيرة في المكانة والاستقرار. ما راجعته بعناية من أوراقك وأرقامك يثمر قريباً، وخطوة عملية واحدة تختصر عليك أشهراً من التردد. لا تستعجل إعلان خطواتك، فالثمار تظهر علناً حين ينضج الوقت تماماً، وهدوءك هو سلاحك الأقوى.",
        ],
        "الجوزاء": [
            "يا جوزاء، أنت من مواليد الهواء الذكي، تحمل فيك مرونة من يقرأ الحياة بزوايا متعددة. الكشف الملكي يقول إن تحولاً هيكلياً في مستوى حياتك ومكانتك يبدأ الآن؛ ما كنت تراه بعيداً يقترب، وما تأجل من خططك يفتح له باب جديد. قرار مصيري قريب يعيد ترتيب أولوياتك، فاختر بعقلك وقلبك معاً.",
            "يا جوزاء، طالعك الملكي يكشف أن الأبواب التي كانت مغلقة أمامك تفتح من جهات لم تتوقعها؛ حديث صادق أو لقاء عابر يحمل مفتاح مرحلة جديدة. ما تعبت عليه بصمت يخرج الآن إلى العلن، فلا تفسده بالعجلة. ثبّت رؤيتك الكبيرة وتجاهل المشتتات الصغيرة، فمرحلة مشرقة تنتظرك قريباً جداً.",
        ],
        "السرطان": [
            "يا سرطان، أنت من مواليد الماء العميق، حملت فيك حدساً يقرأ ما وراء الكلمات. الكشف الملكي يقول إن مرحلة جديدة تبدأ من حيث ظننت أن الأمور توقفت نهائياً، وللأفضل وبشكل ثابت؛ بيتك وقلبك على وشك أن يعرفا استقراراً لم تعرفه من قبل. قرار مهم يلوح في أفقك العاطفي أو العائلي، فامنحه ثقتك.",
            "يا سرطان، طالعك الملكي يكشف أن ثمار صبرك الطويل تظهر علناً عما قريب، وما كنت تظنه بعيداً يبدأ بالاقتراب. الأبواب التي أغلقتها الأيام الماضية تفتح اليوم بهدوء، وقلبك يلتقي بأمان طال انتظاره. حافظ على هدوئك، فالماء العميق الذي يسكنك هو سر قوتك في اللحظات المفصلية.",
        ],
        "الأسد": [
            "يا أسد، أنت من مواليد النار الملكية، حملت فيك هيبة من يفتح الأبواب بحضوره قبل كلامه. الكشف الملكي يقول إن أبواباً كبيرة تتحرك بهدوء في الخلفية دون أن تدري، وستظهر نتائجها في توقيت مفاجئ يغير نظرتك لنفسك. خطوة كنت تؤجلها خوفاً من عدم الجاهزية أصبحت الآن أكثر أماناً، والوقت مناسب لاتخاذها بثقة.",
            "يا أسد، طالعك الملكي يكشف أن مكانتك بين الناس ترتفع بصمت، وما بنيته من هيبة وحضور يثمر علناً في الأيام القادمة. فرصة كبيرة تنتظر مبادرتك، فلا تتردد؛ القرار المصيري القريب يعيد رسم ملامح سنواتك المقبلة. لا تشرح خطواتك للجميع، اكتفِ بالنتائج حين تظهر، فمرحلة مشرقة تنتظرك.",
        ],
        "العذراء": [
            "يا عذراء، أنت من مواليد التراب الدقيق، حملت فيك عقلاً يرى ما لا يراه الآخرون. الكشف الملكي يقول إن خطوة مهنية أو مالية تأخذ وضعها الصحيح قريباً، وما راجعته بعناية سيثمر استقراراً طويل الأمد. مفترق طرق مهم يلوح بالأفق، واختيارك القادم يعيد رسم ملامح سنواتك المقبلة.",
            "يا عذراء، طالعك الملكي يكشف أن ما زرعته بانتظام وانضباط يبدأ بإعطاء ثماره علناً؛ الأبواب التي كانت مغلقة أمامك تفتح الآن بهدوء. فرصة مهنية أو مالية قريبة تحتاج تجهيزاً لا تردداً، فراجع أوراقك وجهز نفسك. حافظ على هدوئك ولا تستعجل إعلان خطواتك، فالثمار تظهر علناً حين ينضج الوقت.",
        ],
        "الميزان": [
            "يا ميزان، أنت من مواليد الهواء المتوازن، حملت فيك حكمة من يوازن بين العقل والقلب. الكشف الملكي يقول إن ما زرعته من علاقات صادقة يثمر الآن علناً، وفرصة كبيرة تدخل حياتك بهدوء. القرار المصيري القادم يعيد ترتيب أولوياتك العاطفية والمهنية معاً.",
            "يا ميزان، طالعك الملكي يكشف أن مرحلة التوازن التي تعيشها اليوم هي مقدمة لمرحلة استقرار أعمق؛ ما كنت تظنه بعيداً يقترب، وما أُجّل من خططك يفتح له باب جديد. فرصة تنتظر إشارة منك، والمبادرة الهادئة أفضل من الانتظار الطويل. حافظ على اتزانك ولا تستعجل إعلان خطواتك.",
        ],
        "العقرب": [
            "يا عقرب، أنت من مواليد الماء العميق، حملت فيك قوة من يتحول من الرماد إلى عنقاء. الكشف الملكي يقول إن مرحلة تحول هيكلي تبدأ من حيث ظننت أن الأمور انتهت؛ أبواب كانت مغلقة تفتح الآن بهدوء. خطوة كنت تؤجلها بدافع الحذر أصبحت أكثر أماناً مما تتصور، والوقت مناسب لاتخاذها.",
            "يا عقرب، طالعك الملكي يكشف أن مرحلة جديدة تبدأ من حيث ظننت أن الطريق توقف، وللأفضل وبشكل ثابت لا رجعة فيه. ثمار صبرك الطويل تظهر علناً، وما كنت تظنه سراً يخرج إلى النور بشكل جميل. استثمر حضورك الهادئ اليوم، فالقوة الحقيقية في ضبط الإيقاع لا في إعلان الخطوات.",
        ],
        "القوس": [
            "يا قوس، أنت من مواليد النار المتفائلة، حملت فيك روح من يسافر نحو الأفق بلا خوف. الكشف الملكي يقول إن تغيير مكان أو مسار جديد يحمل لك حظاً أنقى مما كنت تتوقع، وفرصة كبيرة تدخل بهدوء إذا حافظت على ثباتك. قرار مصيري قريب يعيد رسم ملامح السنوات المقبلة.",
            "يا قوس، طالعك الملكي يكشف أن الأبواب التي كانت مغلقة أمامك تفتح من جهات لم تتوقعها؛ سفر أو تغيير في المسار يحمل لك حظاً أنقى. فرصة كبيرة تنتظر مبادرتك، فلا تتردد. لا تشرح خطواتك للجميع، اكتفِ بالنتائج حين تظهر، فمرحلة مشرقة تنتظرك قريباً جداً.",
        ],
        "الجدي": [
            "يا جدي، أنت من مواليد التراب الطموح، حملت فيك انضباط من يصعد الجبل خطوة خطوة. الكشف الملكي يقول إن ما تعبت عليه الفترة الماضية يخرج الآن إلى العلن، ومكانتك بين الناس ترتفع بصمت. فرصة كبيرة تنتظر مبادرتك، فلا تتردد.",
            "يا جدي، طالعك الملكي يكشف أن مرحلة الصعود التي تعيشها اليوم ليست مجرد تحسن، بل تحول هيكلي في مكانتك ومستوى حياتك. ما زرعته بصمت في سنواتك الماضية يخرج الآن إلى العلن. حافظ على هدوئك، فالقوة الحقيقية في ضبط الإيقاع لا في إعلان الخطوات، ومرحلة جديدة تفتح لك أبواباً لم تكن في الحسبان.",
        ],
        "الدلو": [
            "يا دلو، أنت من مواليد الهواء المبتكر، حملت فيك رؤية من يرى المستقبل قبل أوانه. الكشف الملكي يقول إن طريقك يلتقي بفرصة كانت تبدو بعيدة، واللقاء القريب يحمل مفتاحاً مهماً. خطوة كنت تؤجلها خوفاً من عدم الجاهزية أصبحت الآن أكثر أماناً.",
            "يا دلو، طالعك الملكي يكشف أن استقلالك بحكمتك اليوم هو مفتاح مرحلة جديدة تفتح لك أبواباً لم تكن في الحسبان؛ ما كنت تراه بعيداً يقترب، وما تأجل من خططك يفتح له باب جديد. ثبّت رؤيتك الكبيرة وتجاهل المشتتات الصغيرة، فمرحلة جديدة ومشرقة بانتظارك.",
        ],
        "الحوت": [
            "يا حوت، أنت من مواليد الماء الحالم، حملت فيك حدساً يقرأ ما وراء الكلمات وقلباً يشعر بما لا يقال. الكشف الملكي يقول إن مرحلة جديدة تبدأ من حيث ظننت أن الأمور توقفت، وللأفضل وبشكل ثابت. حديث صادق يفتح باباً كان مغلقاً منذ مدة، فقل ما تشعر به بوضوح راقٍ.",
            "يا حوت، طالعك الملكي يكشف أن ثمار صبرك الطويل تظهر علناً عما قريب، وما كنت تظنه سراً يخرج إلى النور بشكل جميل. قلبك يلتقي بأمان طال انتظاره، وقرار مهم يلوح في أفقك العاطفي أو المهني. لا تفسد ما يبدأ الآن بالعجلة، فمرحلة مشرقة تنتظرك قريباً جداً.",
        ],
    },
}

STYLES = {
    "royal": ["في مجلسك يا {user}، تُقرأ الأوراق بهدوء:", "لحضورك يا {user} هيبة خاصة، وهذه خلاصة الطالع:", "على بساط الكشف يا {user}، تظهر الإشارة التالية:"],
    "mystic": ["همس الطالع يا {user} يقول:", "بين السطور يا {user}، تلمع إشارة خفية:", "الستر ينجلي قليلاً يا {user} ليكشف:"],
    "poetic": ["كضوء الفجر على النوافذ يا {user}، يصل الكشف:", "كأن النسيم يحمل رسالة خاصة يا {user}:", "في دفتر الأيام يا {user}، سطر جديد ينتظرك:"],
    "warm": ["اسمعها من القلب يا {user}،", "بكل هدوء وثقة يا {user}،", "رسالة قريبة لك يا {user}:"],
    "epic": ["خطوتك القادمة يا {user} ليست عادية:", "في مسارك الكبير يا {user}، تبدأ محطة مفصلية:", "أمامك لحظة تستحق الوقوف يا {user}:"],
    "calm": ["خذ نفساً عميقاً يا {user}،", "في صمت اللحظة يا {user}، يتضح التالي:", "بهدوء العارفين يا {user}،"],
    "practical": ["خلاصة طالعك يا {user} باختصار:", "المفيد لك اليوم يا {user}:", "قرار اليوم يختصر عليك الطريق يا {user}:"],
}

STYLE_NAMES = {"royal": "ملكي فخم", "mystic": "غامض عرّافي", "poetic": "شاعري", "warm": "ناصح دافئ", "epic": "ملحمي واثق", "calm": "هادئ روحاني", "practical": "عملي مباشر"}

TIER_RULES = {
    "blue": "تتكلم حصراً عن الحظ اليومي والأحداث القريبة والرسائل والفرص الصغيرة.",
    "purple": "تتكلم حصراً عن الصحة والطاقة والراحة الجسدية والنفسية والتوازن الداخلي.",
    "gold": "تتكلم حصراً عن النصيب والعاطفة والعمل والمال والمستقبل والخطوات المفصلية.",
    "legend": "كشف ملكي شامل وعميق جداً عن مسار الحياة الداخلي والتحولات المصيرية والقرارات الكبرى.",
}

FORTUNE_BANK = {
    "blue": {
        "category": "طالع اليوم",
        "cores": [
            "طاقة اليوم تحمل انفراجة هادئة في مسارك، وتواصل مؤجل ينتظر التوقيت المناسب.",
            "إشارات اليوم تشير إلى تحوّل خفيف في المزاج العام لصالحك، فامنح حدسك مساحة أوسع.",
            "باب صغير ينفتح من جهة لم تكن تحسب لها حساباً، والتفاصيل البسيطة ستقودك للاتجاه الصحيح.",
            "ما كان يشغلك بالأمس يبدأ بفقدان ثقله تدريجياً مع أول خطوة واضحة تخطوها اليوم.",
            "نبض اليوم يشير إلى رسالة أو لقاء يعيد ترتيب أوراقك الداخلية نحو الأفضل.",
            "حضورك الهادئ هو أقوى ما تملك اليوم، فلا تستعجل النتائج قبل اكتمال الصورة.",
            "رياح خفيفة تدفعك نحو فرصة لم تكن في الحسبان، فافتح عينيك على التفاصيل الصغيرة.",
            "شيء مؤجل يعود إلى الواجهة بلطف، ويطلب منك قراراً هادئاً لا متسرعاً.",
            "يوم مناسب لترتيب أولوياتك؛ ما تختاره الآن سيختصر عليك أياماً قادمة.",
            "نبرة صادقة تصل إليك اليوم تحمل مفتاحاً لفهم موقف كان غامضاً.",
            "مساحة الصفاء التي تمنحها لنفسك اليوم ستظهر نتيجتها في حديث أو خطوة قريبة.",
            "الظروف الصغيرة اليوم تصطف لصالحك؛ لا تضيّع توقيت فكرة خطرت في بالك الصباح.",
        ],
        "details": [
            "احتمال رسالة أو اتصال مفاجئ مرتفع اليوم.",
            "التوقيت بعد العصر مناسب لمبادرة صغيرة.",
            "التركيز على أمر واحد أفضل من تشتيت نفسك.",
            "حديث قصير مع شخص قريب يفتح لك باباً.",
            "التفاصيل البسيطة تحمل لك إشارة مهمة.",
            "لحظة صمت قصيرة تعيد ترتيب أفكارك.",
        ],
        "advices": [
            "ثبّت قراراً واحداً مؤجلاً دون تردد.",
            "تعامل مع التفاصيل بهدوء ولا تلتفت للضجيج.",
            "امنح نفسك مساحة صافية بعيداً عن الاستعجال.",
            "استمع أكثر مما تتحدث، فالجواب قادم قريباً.",
            "أنجز المهمة الأهم أولاً قبل البقية.",
            "لا تهمل رسالة أو اتصالاً مؤجلاً اليوم.",
        ],
    },
    "purple": {
        "category": "الطاقة والحضور",
        "cores": [
            "حضورك أقوى من أيام مضت، لكن جسدك يطلب إبطاءً ذكياً لا توقفاً كاملاً.",
            "هناك فرق بين الانشغال بالتفاصيل وإدارة الأهم، وتوازنك الداخلي هو رأس مالك اليوم.",
            "صفاء ذهنك الليلة يساوي مكسب أسبوع كامل، فاسمح لنفسك براحة عميقة.",
            "طاقتك مرتفعة لكنها تحتاج توجيهاً، فاجمع انتباهك في هدف واحد واضح.",
            "نبضك هادئ ومتزن، وحافظ على هذه المساحة الصافية لأنها تجلب قرارات أدق.",
            "رسالة من جسدك: ماء أكثر، نوم أهدأ، وضغط أقل على التفاصيل.",
            "إشارة هادئة إلى أن راحتك النفسية ليست رفاهية بل أولوية اليوم.",
            "عقلك صافٍ لكنه يحتاج مسافة قصيرة من الشاشات والضجيج.",
            "طاقتك المهدورة في التفكير الزائد يمكن تحويلها إلى خطوة عملية واحدة.",
            "حضورك الهادئ يمنح من حولك طمأنينة، فلا تبخل به على نفسك أولاً.",
        ],
        "details": [
            "أفضل وقت للراحة والاسترخاء مساء اليوم.",
            "قلل السهر والكافيين بعد العصر.",
            "خذ فترات توقف قصيرة أثناء العمل.",
            "تمدد وامشِ قليلاً لتجديد الدورة الدموية.",
            "خصّص عشر دقائق صمت بلا هاتف.",
            "اشرب ماءً أكثر وقلل الأكل الثقيل ليلاً.",
        ],
        "advices": [
            "ارفع وتيرة العناية بنفسك اليوم.",
            "اهدئ من إيقاع السهر وخذ قسطاً كافياً.",
            "قلل الضجيج الذهني قبل النوم.",
            "امشِ قليلاً واترك الهاتف بعيداً لدقائق.",
            "رتّب يومك حسب الأولوية لا حسب الطارئ.",
            "اشرب ماءً أكثر وخذ فترات راحة قصيرة.",
        ],
    },
    "gold": {
        "category": "النصيب والمسار",
        "cores": [
            "بوابة قريبة تُفتح لاختيار كنت تتجنبه أو تنتظره منذ زمن، ووقتك الآن مناسب.",
            "في العاطفة أو العمل، الظهور بصدق واضح أفضل من محاولات إرضاء متعبة.",
            "نصيبك يميل لمن يشبه طموحك وهدوءك معاً، فلا تستعجل فالوقت يعمل لصالحك.",
            "خطوة مهنية أو مالية تأخذ وضعها الصحيح قريباً، فراجع أوراقك وجهّز نفسك.",
            "تغيير مكان أو مسار جديد يحمل لك حظاً أنقى مما كنت تتوقع.",
            "حديث صادق يفتح باباً مغلقاً منذ مدة، فلا تخف من قول ما تشعر به بوضوح راقٍ.",
            "فرصة تنتظر إشارة منك، والمبادرة الهادئة أفضل من الانتظار الطويل.",
            "طريقك يلتقي بفرصة كانت تبدو بعيدة، واللقاء القريب يحمل مفتاحاً مهماً.",
            "استقرار قادم يبدأ بترتيب صغير في أوراقك المالية أو العملية.",
            "نصيبك يحمل لوناً من الاستقرار العاطفي، لكنه يحتاج صراحة وهدوءاً.",
        ],
        "details": [
            "راجع أرقامك أو عروضك قبل اتخاذ الخطوة.",
            "احتمال تواصل مهم من جهة عمل أو شخص مهتم.",
            "الوضوح العاطفي اليوم يختصر عليك أشهراً.",
            "فرصة مالية أو وظيفية قريبة تحتاج تجهيزاً.",
            "خطوة تغيير مكان أو مسار تبدو في صالحك.",
            "لا تهمل عرضاً أو فكرة مشروع بسيطاً.",
        ],
        "advices": [
            "خطط بهدوء ولا تستعجل الحصاد.",
            "وازن بين العقل والحدس في قراراتك القريبة.",
            "لا توقّع على شيء قبل مراجعة تفاصيله.",
            "افتح مساحة لحوار صريح ومحترم.",
            "استعد للخطوة القادمة بثقة دون اندفاع.",
            "راجع أرقامك أو أوراقك مرة أخيرة قبل الإقدام.",
        ],
    },
    "legend": {
        "category": "الكشف الملكي الشامل",
        "cores": [
            "خريطة أيامك القادمة تحمل تحولاً هيكلياً في مستوى حياتك ومكانتك بين الناس، فما كنت تراه بعيداً يبدأ بالاقتراب.",
            "ما زرعته بصمت في سنواتك الماضية يخرج الآن إلى العلن، وحافظ على هدوءك حين يلاحظ الآخرون حجم التغيير الذي يحدث فيك.",
            "قوتك الحقيقية في ضبط إيقاعك الداخلي لا في إثبات نفسك لمن لا يستحق، والمرحلة القادمة تكشف معدنك الأصلي.",
            "مفترق طرق مهم يلوح في أفق حياتك، واختيارك القادم لن يغيّر يومك فقط بل سيعيد رسم ملامح السنوات الخمس المقبلة.",
            "طالعك اليوم من أقوى ما يمر عليك في هذه الفترة، فالفرص الكبيرة تنجذب لهيبتك الهادئة ووضوح نيتك رغم كل ما مررت به.",
            "مرحلة جديدة تبدأ من حيث ظننت أن الأمور توقفت نهائياً، وللأفضل وبشكل ثابت لا رجعة فيه.",
            "أبواب كبيرة تتحرك بهدوء في الخلفية دون أن تدري، وستظهر نتائجها في توقيت مفاجئ يغيّر نظرتك لنفسك.",
            "خطوة كنت تؤجلها خوفاً من عدم الجاهزية أصبحت الآن أكثر أماناً مما تتصور، لأنك نضجت أكثر من قبل.",
            "حضورك اليوم يحمل نضجاً جديداً، والناس تشعر به قبل أن تتحدث، فاستثمر هذه الهيبة بهدوء.",
            "بصمتك القادمة ستكون أعمق، والطريق يفتح لك مساحة أوسع للتحرك دون أن تفقد بوصلتك.",
        ],
        "details": [
            "تغيير واضح في التقدير أو المكانة أو الدائرة المحيطة بك.",
            "قرار مصيري قريب يعيد ترتيب أولويات حياتك من جذورها.",
            "فرصة كبيرة تدخل بهدوء إذا حافظت على ثباتك الداخلي.",
            "ثمار صبرك الطويل تظهر علناً عما قريب أمام الجميع.",
            "ثقتك الهادئة اليوم هي مفتاحك الأكبر لفتح ما كان مغلقاً.",
            "أبواب كانت مغلقة تفتح من جهة غير متوقعة.",
        ],
        "advices": [
            "حافظ على اتزانك ولا تستعجل إعلان خطواتك الكبيرة.",
            "ثبّت رؤيتك الكبيرة وتجاهل المشتتات الصغيرة التي تحاول كسر تركيزك.",
            "استثمر حضورك الهادئ اليوم فهو أقوى من أي كلام.",
            "افتح باباً لفرصة كبيرة دون تردد، فالتوقيت يعمل لصالحك.",
            "خلي قرارك واضحاً وصامتاً حتى ينضج تماماً في وقته.",
            "ضع خطتك الكبيرة على ورق واستمر بخطوة واحدة يومياً بثبات.",
        ],
    },
}

LEGEND_EXTRAS = [
    "اعلم أن مرحلة الصعود لا تحتاج ضجيجاً، بل تحتاج ثباتاً هادئاً وإيماناً بما بنيته من سنين.",
    "الناس تشعر بثقل حضورك قبل أن تتكلم، فاستثمر هيبتك في فتح الأبواب التي كانت موصدة.",
    "القرار الذي تتهيب منه ليس بعيداً، بل أصبح أقرب للصواب مما تظن حين تنظر إليه بهدوء.",
    "ثمار سنواتك ليست وليدة الحظ، بل وليدة صبر لا يعرفه إلا القليلون.",
    "المفصل في حياتك ليس ما تقوله، بل ما تستمر فيه بصمت حين يتشتت الآخرون.",
    "أبواب الرزق والمكانة تتحرك تجاهك بهدوء، فلا تفسد ذلك بالعجلة أو القلق.",
    "أنت في مرحلة نضج نادرة، والفرص الكبيرة تعرف صاحبها وتأتي في وقتها.",
    "ما فقدته سابقاً كان تمهيداً لما هو أكبر وأثبت؛ ثق أن الترتيب الإلهي أدق من خططك.",
    "لا تقارن بدايتك بنهايات الآخرين؛ طريقك طويل لكنه يصنع منك نسخة أقوى.",
    "هذه الفترة مفصلية: قرار واحد صادق سيعيد ترتيب سنواتك القادمة كلها.",
]

CLOSINGS = [
    "والنتيجة بيدك، فاختر خطوتك بهدوء.",
    "ثق بما يبدأ الآن، فهو بداية صحيحة.",
    "أغلق باب التردد وافتح باب التجربة.",
    "الطريق يظهر لمن يسير بثبات.",
    "خلي نيتك صافية، والباقي يأتي في وقته.",
    "تذكّر أن الهدوء قوة لا ضعف.",
    "كل خطوة صادقة اليوم تشبه بذرة لغدٍ أجمل.",
]

FOCUS_MAP = {
    "صحة": "الصحة والطاقة", "صحتي": "الصحة والطاقة",
    "تعب": "الراحة والطاقة", "نوم": "الراحة والطاقة",
    "طاقة": "الطاقة", "نصيب": "النصيب", "حب": "الحب والنصيب",
    "زواج": "النصيب", "حظ": "الحظ", "رزق": "الرزق",
    "شغل": "العمل والرزق", "مستقبل": "المستقبل", "برج": "البرج",
}

clients = set()
leaderboard = {}
events_log = []
event_counter = 0
live_task = None
live_client = None
live_state = "idle"
last_error = ""

global_recent_cores = deque(maxlen=18)
global_recent_details = deque(maxlen=10)
global_recent_advices = deque(maxlen=10)
global_recent_texts = deque(maxlen=60)
user_recent_texts = {}
user_recent_cores = {}
last_style_per_user = {}
user_comments = {}
user_focus = {}
user_zodiac = {}
GEN_SEM = asyncio.Semaphore(3)


def zodiac_from_date(month: int, day: int) -> str:
    if (month == 3 and day >= 21) or (month == 4 and day <= 19): return "الحمل"
    if (month == 4 and day >= 20) or (month == 5 and day <= 20): return "الثور"
    if (month == 5 and day >= 21) or (month == 6 and day <= 20): return "الجوزاء"
    if (month == 6 and day >= 21) or (month == 7 and day <= 22): return "السرطان"
    if (month == 7 and day >= 23) or (month == 8 and day <= 22): return "الأسد"
    if (month == 8 and day >= 23) or (month == 9 and day <= 22): return "العذراء"
    if (month == 9 and day >= 23) or (month == 10 and day <= 22): return "الميزان"
    if (month == 10 and day >= 23) or (month == 11 and day <= 21): return "العقرب"
    if (month == 11 and day >= 22) or (month == 12 and day <= 21): return "القوس"
    if (month == 12 and day >= 22) or (month == 1 and day <= 19): return "الجدي"
    if (month == 1 and day >= 20) or (month == 2 and day <= 18): return "الدلو"
    if (month == 2 and day >= 19) or (month == 3 and day <= 20): return "الحوت"
    return ""


def detect_zodiac(text: str) -> str:
    t = (text or "").strip()
    if not t: return ""
    low = t.lower()
    for sign, aliases in ZODIAC_ALIASES.items():
        for alias in aliases:
            pattern = rf"(?<![\u0600-\u06FFa-zA-Z]){re.escape(alias)}(?![\u0600-\u06FFa-zA-Z])"
            if re.search(pattern, low, flags=re.IGNORECASE):
                return sign
    month = 0
    for mname, mnum in ARABIC_MONTHS.items():
        if mname in low or mname in t:
            month = mnum
            break
    if month > 0:
        nums = re.findall(r"\d{1,2}", t)
        for n in nums:
            v = int(n)
            if 1 <= v <= 31:
                return zodiac_from_date(month, v)
    m = re.search(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})", t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= 31 and 1 <= b <= 12: return zodiac_from_date(b, a)
        if 1 <= b <= 31 and 1 <= a <= 12: return zodiac_from_date(a, b)
    return ""


def resolve_tier(gift_name: str, diamonds: int = 0) -> str:
    if diamonds >= 5000:
        return "legend"
    if diamonds >= 1000:
        return "gold"
    if diamonds >= 500:
        return "purple"
    if diamonds >= 200:
        return "blue"
    return ""


def resolve_gift_icon(gift_name: str, tier: str = "blue") -> str:
    name = (gift_name or "").strip().lower()
    if name in GIFT_ICONS: return GIFT_ICONS[name]
    for k, v in GIFT_ICONS.items():
        if k in name: return v
    return {"blue": "🔮", "purple": "🌿", "gold": "👑", "legend": "🌟"}.get(tier, "🎁")


def detect_focus(text: str) -> str:
    t = (text or "").lower()
    for k, v in FOCUS_MAP.items():
        if k in t: return v
    return ""


def clean_fortune(text: str, max_len: int = 300) -> str:
    t = text or ""
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", t)
    t = re.sub(r"[0-9٠-٩%]+", "", t)
    t = re.sub(r"(🔢|🎨|⚡|💎|\|)", " ", t)
    t = re.sub(r"\s+", " ", t).strip().strip('"\'«»“”`')
    if len(t) > max_len: t = t[:max_len].rsplit(" ", 1)[0]
    return t


def clean_tts_text(text: str) -> str:
    t = text or ""
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", t)
    t = re.sub(r"(🔢|🎨|⚡|💎|\|)", " ", t)
    t = re.sub(r"[^\u0600-\u06FFa-zA-Z\s،.!؟:؛\-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:2500]


def pick_fresh(items, global_hist, user_hist, fallback_hist):
    candidates = [x for x in items if x not in global_hist and x not in user_hist]
    if not candidates: candidates = [x for x in items if x not in user_hist]
    if not candidates: candidates = list(items)
    choice = random.choice(candidates)
    global_hist.append(choice)
    fallback_hist.append(choice)
    return choice


def compose_local_fortune(tier: str, user: str, handle: str, focus: str = "", zodiac: str = ""):
    bank = FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"]
    user_cores = user_recent_cores.setdefault(user, deque(maxlen=4))
    style_options = [s for s in STYLES.keys() if s != last_style_per_user.get(user)]
    style = random.choice(style_options or list(STYLES.keys()))
    last_style_per_user[user] = style
    opening = random.choice(STYLES[style]).format(user=user or "صاحب الكشف")
    closing = random.choice(CLOSINGS)

    # بطاقة طالع اليوم: لا تقرأ البرج إلا إذا كتبه المشاهد بالتعليق
    if tier == "blue" and not zodiac:
        msg = "🌙 أرسل بالتعليق اسمك ومواليدك أو برجك لنقرأ طالعك."
        user_recent_texts.setdefault(user, deque(maxlen=5)).append(msg)
        global_recent_texts.append(msg)
        return "بطاقة طالع اليوم", msg, style, ""

    if zodiac and zodiac in ZODIAC_FORTUNES.get(tier, {}):
        z_msgs = ZODIAC_FORTUNES[tier][zodiac]
        if tier == "legend":
            z_core1 = z_msgs[0]
            z_core2 = z_msgs[1] if len(z_msgs) > 1 else z_msgs[0]
            extras = random.sample(LEGEND_EXTRAS, 3)
            advice = random.choice(bank["advices"])
            detail = random.choice(bank["details"])
            fortune = clean_fortune(
                f"{opening} {z_core1} {z_core2} {detail} {advice} {extras[0]} {extras[1]} {extras[2]} {closing}",
                max_len=1200
            )
            cat = f"الكشف الملكي — {zodiac} {ZODIAC_SYMBOLS.get(zodiac,'')}"
        else:
            z_core = random.choice([m for m in z_msgs if m not in user_cores] or z_msgs)
            user_cores.append(z_core)
            advice = pick_fresh(bank["advices"], global_recent_advices, user_cores, user_cores)
            fortune = clean_fortune(f"{opening} {z_core} {advice} {closing}", max_len=440)
            cat = bank["category"]
        user_recent_texts.setdefault(user, deque(maxlen=5)).append(fortune)
        global_recent_texts.append(fortune)
        return cat, fortune, style, zodiac

    core = pick_fresh(bank["cores"], global_recent_cores, user_cores, user_cores)
    detail = pick_fresh(bank["details"], global_recent_details, user_cores, user_cores)
    advice = pick_fresh(bank["advices"], global_recent_advices, user_cores, user_cores)

    if tier == "legend":
        second_core = pick_fresh(bank["cores"], global_recent_cores, user_cores, user_cores)
        extras = random.sample(LEGEND_EXTRAS, 3)
        raw_fortune = f"{opening} {core} {second_core} {detail} {advice} {extras[0]} {extras[1]} {extras[2]} {closing}"
        max_len = 1200
    else:
        extra = ""
        if focus:
            extra = f" وما يشغلك بخصوص {focus} يستحق نظرة أعمق."
        elif user_comments.get(user):
            last_c = clean_fortune(user_comments[user][-1])[:24]
            if last_c: extra = f" وكلامك «{last_c}» يحمل إشارة واضحة."
        raw_fortune = f"{opening} {core} {detail} {advice} {extra} {closing}"
        max_len = 440

    fortune = clean_fortune(raw_fortune, max_len=max_len)
    user_recent_texts.setdefault(user, deque(maxlen=5)).append(fortune)
    global_recent_texts.append(fortune)
    return bank["category"], fortune, style, ""


def call_gen_service(messages, max_tokens: int = 240):
    payload = json.dumps({"model": GEN_ENGINE, "messages": messages, "temperature": 1.0, "max_tokens": max_tokens}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(GEN_URL, data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {GEN_API_KEY}", "User-Agent": "NovaCardsLive/1.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=GEN_TIMEOUT) as resp:
        body = resp.read().decode("utf-8", "ignore")
    obj = json.loads(body)
    choices = obj.get("choices") or []
    if not choices: return ""
    return (choices[0].get("message") or {}).get("content") or ""


async def generate_ai_fortune(tier, user, handle, gift_name, count, diamonds, entry, rank, follow_role, focus, style, prev_list, zodiac=""):
    if not GEN_API_KEY: return None, None
    category = (FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"])["category"]
    if tier == "blue" and not zodiac:
        return category, "🌙 أرسل بالتعليق اسمك ومواليدك أو برجك لنقرأ طالعك."

    is_legend = (tier == "legend")
    max_len = 1150 if is_legend else 340
    min_len = 500 if is_legend else 40
    max_tokens = 950 if is_legend else 280
    context = {"اسم_المشاهد": user, "اليوزر": handle or user, "الهدية": gift_name, "دياموندات": diamonds, "ترتيبه": rank, "برج_المشاهد": zodiac or "غير معروف", "آخر_تعليقاته": list(user_comments.get(user, []))[-3:], "نوع_البطاقة": category, "قاعدة_موضوع_البطاقة": TIER_RULES.get(tier, ""), "كشوف_سابقة_لا_تكررها": prev_list[-5:]}
    guide = (
        "أنت كاتب نصوص كشف طالع وتاروت راقٍ وفخم لبث تيك توك. "
        + ("اكتب كشفاً ملكياً استثنائياً عميقاً ومميزاً جداً من ثماني إلى عشر جمل بالعربية الفصحى الراقية (بحد أقصى 1050 حرف) يتناول مسار حياة صاحب الهدية بالتفصيل: تحولاته الداخلية، صبره الطويل، مكانته القادمة، القرار المصيري، تحذير لطيف من التشتت، وبشارة واضحة للمرحلة المقبلة. اجعله أطول وأعمق من أي كشف آخر لأنه بطاقة غالية. " if is_legend else "اكتب ثلاث جمل بالعربية الفصحى الراقية (بحد أقصى 260 حرف). ")
        + "إذا كان برج المشاهد معروفاً اجعل الكشف مخصصاً له بالاسم. ممنوع ذكر الأرقام والنسب المئوية أو الإيموجي أو الكلام الطفولي. لا تشخيص طبي ولا وعود مالية مؤكدة. اكتب النص فقط بدون عناوين."
    )
    try:
        async with GEN_SEM:
            raw = await asyncio.wait_for(asyncio.to_thread(call_gen_service, [{"role": "system", "content": guide}, {"role": "user", "content": json.dumps(context, ensure_ascii=False)}], max_tokens), timeout=GEN_TIMEOUT + 1.0)
        candidate = clean_fortune(raw, max_len=max_len)
        if candidate and len(candidate) >= min_len and candidate not in prev_list and candidate not in global_recent_texts:
            global_recent_texts.append(candidate)
            user_recent_texts.setdefault(user, deque(maxlen=5)).append(candidate)
            return category, candidate
    except Exception as e:
        print(f"[GEN] fallback fast: {e}", flush=True)
    return None, None


def update_leaderboard(user, avatar, diamonds, count=1):
    if not user: return None
    entry = leaderboard.get(user)
    if not entry:
        entry = {"user": user, "avatar": avatar or "", "diamonds": 0, "gifts": 0}
        leaderboard[user] = entry
    if avatar and not entry["avatar"]: entry["avatar"] = avatar
    entry["diamonds"] += max(0, diamonds) * max(1, count)
    entry["gifts"] += max(1, count)
    return entry


def get_top_leaderboard(limit=5):
    return sorted(leaderboard.values(), key=lambda x: (x["diamonds"], x["gifts"]), reverse=True)[:limit]


def get_user_rank(user: str) -> int:
    for i, item in enumerate(get_top_leaderboard(limit=999), 1):
        if item.get("user") == user: return i
    return 0


def record_comment(user: str, text: str):
    if not user or not text: return ""
    user_comments.setdefault(user, deque(maxlen=4)).append(text[:120])
    focus = detect_focus(text)
    if focus: user_focus[user] = focus
    z = detect_zodiac(text)
    if z and user_zodiac.get(user) != z:
        user_zodiac[user] = z
        return z
    return ""


async def broadcast(data):
    payload = json.dumps(data, ensure_ascii=False)
    dead = []
    for ws in list(clients):
        try: await ws.send_text(payload)
        except Exception: dead.append(ws)
    for ws in dead: clients.discard(ws)


async def push_event(data):
    global event_counter
    event_counter += 1
    item = dict(data); item["id"] = event_counter; item["ts"] = time.time()
    events_log.append(item)
    if len(events_log) > 200: del events_log[:-200]
    await broadcast(item)
    return item


async def broadcast_status():
    await push_event({"type": "status", "username": ACTIVE_USERNAME, "state": live_state, "connected": live_state == "connected", "error": last_error, "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts)})


def make_client(username):
    c = TikTokLiveClient(unique_id=username)

    @c.on(ConnectEvent)
    async def on_connect(event: ConnectEvent):
        global live_state, last_error
        live_state = "connected"; last_error = ""
        print(f"[LIVE] Connected @{event.unique_id}", flush=True)
        await push_event({"type": "connect", "user": event.unique_id})
        await broadcast_status()

    @c.on(GiftEvent)
    async def on_gift(event: GiftEvent):
        if event.gift.streakable and event.streaking and (event.repeat_count or 1) > 1:
            return

        name = event.gift.name or ""
        diamonds = event.gift.diamond_count or GIFT_DIAMONDS.get(name.lower(), 10)
        tier = resolve_tier(name, diamonds)
        if not tier:
            print(f"[GIFT] ignored (below 200): {event.user.nickname} -> {name} ({diamonds}💎)", flush=True)
            return

        gift_icon = resolve_gift_icon(name, tier)
        avatar = ""
        try:
            if event.user.avatar_thumb and event.user.avatar_thumb.url_list:
                avatar = event.user.avatar_thumb.url_list[0]
        except Exception: pass
        count = event.repeat_count or 1
        handle = getattr(event.user, "unique_id", "") or ""
        follow_role = str(getattr(event.user, "follow_role", "") or "")
        zodiac = user_zodiac.get(event.user.nickname, "")

        print(f"[GIFT] {event.user.nickname} ({zodiac or '-'}) {gift_icon} -> {name} x{count} ({diamonds}💎) => {tier}", flush=True)

        entry = update_leaderboard(event.user.nickname, avatar, diamonds, count)
        rank = get_user_rank(event.user.nickname)
        focus = user_focus.get(event.user.nickname, "")
        prev_list = list(user_recent_texts.get(event.user.nickname, []))

        category, fortune, style, used_zodiac = compose_local_fortune(tier, event.user.nickname, handle, focus, zodiac)

        ev = await push_event({
            "type": "gift", "user": event.user.nickname, "handle": handle, "avatar": avatar,
            "gift": name, "gift_icon": gift_icon, "count": count, "diamonds": diamonds * count,
            "tier": tier, "category": category, "fortune": fortune,
            "style": STYLE_NAMES.get(style, "") if style else "",
            "zodiac": used_zodiac, "zodiac_symbol": ZODIAC_SYMBOLS.get(used_zodiac, ""),
        })
        base_id = ev["id"]
        await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

        async def ai_upgrade():
            if not GEN_API_KEY: return
            new_cat, new_fort = await generate_ai_fortune(tier, event.user.nickname, handle, name, count, diamonds * count, entry or {}, rank, follow_role, focus, style or "", prev_list, zodiac)
            if new_fort and new_fort != fortune:
                await push_event({
                    "type": "gift", "base_id": base_id, "user": event.user.nickname, "handle": handle,
                    "avatar": avatar, "gift": name, "gift_icon": gift_icon, "count": count, "tier": tier,
                    "category": new_cat or category, "fortune": new_fort,
                    "style": STYLE_NAMES.get(style, "") if style else "",
                    "zodiac": used_zodiac, "zodiac_symbol": ZODIAC_SYMBOLS.get(used_zodiac, ""), "upgrade": True,
                })
        asyncio.create_task(ai_upgrade())

    @c.on(CommentEvent)
    async def on_comment(event: CommentEvent):
        z = record_comment(event.user.nickname, event.comment)
        await push_event({"type": "comment", "user": event.user.nickname, "text": event.comment})
        if z:
            await push_event({"type": "zodiac_set", "user": event.user.nickname, "zodiac": z, "symbol": ZODIAC_SYMBOLS.get(z, "🔮")})

    return c


async def run_live_client(c):
    global live_state, last_error
    while True:
        try:
            live_state = "connecting"; last_error = ""
            await broadcast_status()
            print(f"[LIVE] Connecting @{ACTIVE_USERNAME} ...", flush=True)
            await c.start()
        except asyncio.CancelledError:
            live_state = "idle"; raise
        except Exception as e:
            live_state = "error"; last_error = str(e)[:180]
            print(f"[LIVE] Error: {e}", flush=True)
            await broadcast_status()
        await asyncio.sleep(4)


async def switch_username(new_username: str):
    global ACTIVE_USERNAME, live_task, live_client, live_state, last_error
    raw = (new_username or "").strip()
    if "tiktok.com/@" in raw:
        raw = raw.split("@")[-1].split("/")[0].split("?")[0]
    clean = raw.lstrip("@").strip()
    if not clean: return {"ok": False, "error": "اكتب اسم يوزر تيك توك أول"}
    if live_task and not live_task.done(): live_task.cancel()
    live_task = None
    old_client = live_client
    if old_client:
        async def _close_old(cl):
            try:
                if hasattr(cl, "disconnect"): await asyncio.wait_for(cl.disconnect(), timeout=1.5)
            except Exception: pass
        asyncio.create_task(_close_old(old_client))
    live_client = None
    ACTIVE_USERNAME = clean; live_state = "connecting"; last_error = ""
    try:
        with open("tiktok_username.txt", "w", encoding="utf-8") as f: f.write(clean)
    except Exception: pass
    live_client = make_client(clean)
    live_task = asyncio.create_task(run_live_client(live_client))
    await broadcast_status()
    return {"ok": True, "username": clean, "state": live_state}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global live_task, live_client, live_state
    if ACTIVE_USERNAME:
        live_client = make_client(ACTIVE_USERNAME)
        live_task = asyncio.create_task(run_live_client(live_client))
    else:
        live_state = "no_user"
    yield
    if live_task:
        live_task.cancel()
        try: await live_task
        except Exception: pass


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def index():
    if os.path.isfile("index.html"):
        return FileResponse("index.html", media_type="text/html", headers={"Cache-Control": "no-store"})
    return HTMLResponse("<h1>index.html not found</h1>", status_code=404)


@app.get("/health")
async def health():
    return {"status": "ok", "username": ACTIVE_USERNAME or None, "state": live_state, "error": last_error, "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts), "clients": len(clients), "version": "v1018"}


@app.get("/api/config")
async def api_config():
    return {"username": ACTIVE_USERNAME or "", "state": live_state, "error": last_error, "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts), "last_id": event_counter, "version": "v1018"}


@app.get("/api/tts")
async def api_tts(text: str = Query(default=""), voice: str = Query(default="ar-SA-HamedNeural")):
    if edge_tts is None:
        return JSONResponse({"ok": False, "error": "edge_tts_not_installed"}, status_code=503)
    clean = clean_tts_text(text)
    if not clean:
        return JSONResponse({"ok": False, "error": "empty_text"}, status_code=400)
    try:
        comm = edge_tts.Communicate(clean, voice)
        buf = bytearray()
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                buf.extend(chunk["data"])
        if not buf:
            return JSONResponse({"ok": False, "error": "no_audio"}, status_code=502)
        return Response(content=bytes(buf), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception as e:
        print(f"[TTS] error: {e}", flush=True)
        return JSONResponse({"ok": False, "error": str(e)[:140]}, status_code=503)


@app.get("/api/poll")
async def api_poll(since: int = 0):
    new_events = [e for e in events_log if e["id"] > since]
    return {"events": new_events, "last_id": event_counter, "top": get_top_leaderboard(), "username": ACTIVE_USERNAME or "", "state": live_state, "error": last_error, "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts), "version": "v1018"}


@app.post("/api/set-user")
async def api_set_user(username: str = Query(default="")):
    return await switch_username(username)


@app.get("/api/set-user/{username}")
async def api_set_user_get(username: str):
    return await switch_username(username)


@app.get("/leaderboard")
async def get_leaderboard():
    return {"top": get_top_leaderboard()}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        await ws.send_text(json.dumps({"type": "leaderboard", "top": get_top_leaderboard()}, ensure_ascii=False))
        await ws.send_text(json.dumps({"type": "status", "username": ACTIVE_USERNAME, "state": live_state, "connected": live_state == "connected", "error": last_error, "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts)}, ensure_ascii=False))
        while True: await ws.receive_text()
    except WebSocketDisconnect: clients.discard(ws)
    except Exception: clients.discard(ws)


@app.get("/test/card/{tier}")
async def test_card(tier: str, user: str = "ضيف_اللايف", handle: str = "guest", focus: str = "", zodiac: str = ""):
    tier = tier if tier in FORTUNE_BANK else "blue"
    diamonds = {"blue": 200, "purple": 500, "gold": 1000, "legend": 5000}.get(tier, 200)
    icon = {"blue": "🔮", "purple": "🌿", "gold": "👑", "legend": "🌟"}.get(tier, "🎁")
    entry = update_leaderboard(user, "", diamonds, 1)
    rank = get_user_rank(user)
    if focus: user_focus[user] = focus
    if zodiac and zodiac in ZODIAC_SYMBOLS: user_zodiac[user] = zodiac
    prev_list = list(user_recent_texts.get(user, []))
    category, fortune, style, used_zodiac = compose_local_fortune(tier, user, handle, focus or user_focus.get(user, ""), user_zodiac.get(user, ""))
    ev = await push_event({"type": "gift", "user": user, "handle": handle, "gift": icon, "gift_icon": icon, "count": 1, "diamonds": diamonds, "tier": tier, "category": category, "fortune": fortune, "style": STYLE_NAMES.get(style, "") if style else "", "zodiac": used_zodiac, "zodiac_symbol": ZODIAC_SYMBOLS.get(used_zodiac, "")})
    base_id = ev["id"]
    await push_event({"type": "leaderboard", "top": get_top_leaderboard()})
    return {"id": base_id, "tier": tier, "category": category, "fortune": fortune, "zodiac": used_zodiac, "zodiac_symbol": ZODIAC_SYMBOLS.get(used_zodiac, ""), "gift_icon": icon, "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts)}


@app.get("/test/comment")
async def test_comment(text: str = "صحتي تعبانة شوي", user: str = "ضيف_اللايف"):
    z = record_comment(user, text)
    await push_event({"type": "comment", "user": user, "text": text})
    if z: await push_event({"type": "zodiac_set", "user": user, "zodiac": z, "symbol": ZODIAC_SYMBOLS.get(z, "🔮")})
    return {"sent": text, "focus": user_focus.get(user, ""), "zodiac": user_zodiac.get(user, "")}


@app.get("/test/reset")
async def test_reset():
    global events_log, event_counter
    leaderboard.clear(); global_recent_cores.clear(); global_recent_details.clear(); global_recent_advices.clear(); global_recent_texts.clear()
    user_recent_texts.clear(); user_recent_cores.clear(); last_style_per_user.clear(); user_comments.clear(); user_focus.clear(); user_zodiac.clear()
    events_log.clear(); event_counter = 0
    await broadcast({"type": "leaderboard", "top": []})
    return {"reset": True, "cleared_events": True}

@app.get("/test/ai")
async def test_ai():
    if not GEN_API_KEY:
        return {"ok": False, "reason": "GEN_API_KEY not set"}
    try:
        raw = await asyncio.wait_for(
            asyncio.to_thread(call_gen_service, [
                {"role": "system", "content": "رد بجملة واحدة فقط بالعربية."},
                {"role": "user", "content": "قل: المفتاح شغال"},
            ], 50),
            timeout=10,
        )
        return {"ok": True, "reply": raw[:120], "model": GEN_ENGINE}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
