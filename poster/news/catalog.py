"""Approved publisher catalog: feeds, newsroom paths, hosts and per-source metadata.

To add a publisher, extend NEWS_FEEDS and (if needed) SOURCE_CATEGORIES/PUBLISHER_HOSTS.
See SOURCES.md for the human-readable list.
"""
from __future__ import annotations

NEWS_FEEDS = (
    ("OpenAI", "https://openai.com/news/rss.xml", "openai.com"),
    ("NVIDIA", "https://blogs.nvidia.com/feed/", "blogs.nvidia.com"),
    ("Google AI", "https://blog.google/technology/ai/rss/", "blog.google"),
    ("AMD", "https://ir.amd.com/news-events/press-releases/rss", "ir.amd.com"),
    ("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/", "www.microsoft.com"),
    ("Apple", "https://www.apple.com/newsroom/rss-feed.rss", "www.apple.com"),
    ("Meta", "https://about.fb.com/news/feed/", "about.fb.com"),
    ("Microsoft", "https://blogs.microsoft.com/feed/", "blogs.microsoft.com"),
    ("Xbox", "https://news.xbox.com/en-us/feed/", "news.xbox.com"),
    ("PlayStation", "https://blog.playstation.com/feed/", "blog.playstation.com"),
    ("Samsung", "https://news.samsung.com/global/feed", "news.samsung.com"),
    ("Google Devices", "https://blog.google/products-and-platforms/devices/pixel/rss/", "blog.google"),
    ("NASA", "https://www.nasa.gov/news-release/feed/", "www.nasa.gov"),
    ("Amazon", "https://www.aboutamazon.com/rss/feed.rss", "www.aboutamazon.com"),
    ("AWS", "https://aws.amazon.com/blogs/aws/feed/", "aws.amazon.com"),
    ("AWS Machine Learning", "https://aws.amazon.com/blogs/machine-learning/feed/", "aws.amazon.com"),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml", "deepmind.google"),
    ("GitHub", "https://github.blog/feed/", "github.blog"),
    ("Cloudflare", "https://blog.cloudflare.com/rss/", "blog.cloudflare.com"),
    ("Cisco", "https://blogs.cisco.com/feed", "blogs.cisco.com"),
    ("Salesforce", "https://www.salesforce.com/news/feed/?bc=DB", "www.salesforce.com"),
    ("Stripe", "https://stripe.com/blog/feed.rss", "stripe.com"),
    ("Mozilla", "https://blog.mozilla.org/en/feed/", "blog.mozilla.org"),
    ("IBM", "https://newsroom.ibm.com/announcements?pagetemplate=rss", "newsroom.ibm.com"),
    # These publishers use official newsrooms/sitemaps instead of public RSS.
    ("Figma", "https://www.figma.com/blog/", "www.figma.com"),
    ("Anthropic", "https://www.anthropic.com/news", "www.anthropic.com"),
    ("Notion", "https://www.notion.com/blog", "www.notion.com"),
    ("JPMorganChase", "https://www.jpmorganchase.com/sitemap.xml", "www.jpmorganchase.com"),
    ("Comcast", "https://corporate.comcast.com/press", "corporate.comcast.com"),
    # Gaming news, launches & leaks.
    ("IGN", "https://www.ign.com/rss/articles/feed", "www.ign.com"),
    ("Eurogamer", "https://www.eurogamer.net/feed/news", "www.eurogamer.net"),
    ("PC Gamer", "https://www.pcgamer.com/rss/", "www.pcgamer.com"),
    ("Polygon", "https://www.polygon.com/rss/index.xml", "www.polygon.com"),
    # Latest mobile news, flagships & leaks/rumors.
    ("9to5Mac", "https://9to5mac.com/feed/", "9to5mac.com"),
    ("9to5Google", "https://9to5google.com/feed/", "9to5google.com"),
    ("Android Authority", "https://www.androidauthority.com/feed/", "www.androidauthority.com"),
    ("Android Police", "https://www.androidpolice.com/feed/", "www.androidpolice.com"),
    ("MacRumors", "https://feeds.macrumors.com/MacRumors-All", "www.macrumors.com"),
    # Latest tech news, upcoming hardware, gadgets & rumors.
    ("The Verge", "https://www.theverge.com/rss/index.xml", "www.theverge.com"),
    ("TechCrunch", "https://techcrunch.com/feed/", "techcrunch.com"),
    ("Tom's Hardware", "https://www.tomshardware.com/feeds.xml", "www.tomshardware.com"),
    ("XDA Developers", "https://www.xda-developers.com/feed/", "www.xda-developers.com"),
    ("Engadget", "https://www.engadget.com/rss.xml", "www.engadget.com"),
    ("Gizmodo", "https://gizmodo.com/feed", "gizmodo.com"),
    ("TechSpot", "https://www.techspot.com/backend.xml", "www.techspot.com"),
    ("NotebookCheck", "https://www.notebookcheck.net/News.152.100.html", "www.notebookcheck.net"),
    # Expanded AI, deep tech & big-tech engineering blogs.
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "arstechnica.com"),
    ("MIT Technology Review", "https://www.technologyreview.com/feed/", "www.technologyreview.com"),
    ("Wired", "https://www.wired.com/feed/rss", "www.wired.com"),
    ("Hugging Face Blog", "https://huggingface.co/blog/feed.xml", "huggingface.co"),
    ("Mistral AI", "https://mistral.ai/news", "mistral.ai"),
    ("Cohere", "https://cohere.com/blog", "cohere.com"),
    ("Netflix TechBlog", "https://netflixtechblog.com/feed", "netflixtechblog.com"),
    ("Discord Engineering", "https://discord.com/blog/rss.xml", "discord.com"),
    ("Uber Engineering", "https://www.uber.com/en-US/blog/engineering/rss/", "www.uber.com"),
    # Hardware & silicon newsrooms.
    ("Intel", "https://newsroom.intel.com/feed/", "newsroom.intel.com"),
    ("Qualcomm", "https://www.qualcomm.com/news/releases/rss", "www.qualcomm.com"),
    ("ARM", "https://newsroom.arm.com/feed", "newsroom.arm.com"),
    ("VideoCardz", "https://videocardz.com/rss-feed", "videocardz.com"),
    ("ServeTheHome", "https://www.servethehome.com/feed/", "www.servethehome.com"),
    # Expanded gaming news & platforms.
    ("Nintendo", "https://www.nintendo.com/us/whatsnew/", "www.nintendo.com"),
    ("Steam News", "https://store.steampowered.com/feeds/news.xml", "store.steampowered.com"),
    ("VGC", "https://www.videogameschronicle.com/feed/", "www.videogameschronicle.com"),
    ("Gematsu", "https://www.gematsu.com/feed", "www.gematsu.com"),
    ("GamesRadar+", "https://www.gamesradar.com/feeds.xml", "www.gamesradar.com"),
    # Film & streaming.
    ("Variety", "https://variety.com/v/film/feed/", "variety.com"),
    ("The Hollywood Reporter", "https://www.hollywoodreporter.com/c/movies/feed/", "www.hollywoodreporter.com"),
    ("Deadline", "https://deadline.com/v/film/feed/", "deadline.com"),
    ("Collider", "https://collider.com/feed/", "collider.com"),
    ("Netflix Tudum", "https://www.netflix.com/tudum/articles", "www.netflix.com"),
    # Tech careers & engineering industry.
    ("Pragmatic Engineer", "https://newsletter.pragmaticengineer.com/feed", "newsletter.pragmaticengineer.com"),
    ("Stack Overflow Blog", "https://stackoverflow.blog/feed/", "stackoverflow.blog"),
    ("Levels.fyi", "https://www.levels.fyi/blog/feed.xml", "www.levels.fyi"),
    # India tech, startups & space.
    ("ISRO", "https://www.isro.gov.in/Press.html", "www.isro.gov.in"),
    ("Inc42", "https://inc42.com/feed/", "inc42.com"),
    ("Entrackr", "https://entrackr.com/rss", "entrackr.com"),
)


SOURCE_CATEGORIES = {
    "Apple": "Tech Industry", "Meta": "Tech Industry", "Microsoft": "Tech Industry",
    "Xbox": "Video Games", "PlayStation": "Video Games", "Samsung": "New Technology",
    "Google Devices": "Mobile Phones", "NASA": "Space Programs",
    "Amazon": "Tech Industry", "AWS": "Cloud Computing",
    "AWS Machine Learning": "Machine Learning", "Google DeepMind": "Artificial Intelligence",
    "GitHub": "Developer Tools", "Cloudflare": "Cybersecurity", "Cisco": "Connectivity",
    "Salesforce": "Productivity", "Stripe": "Financial Technology", "Mozilla": "Developer Tools",
    "IBM": "Tech Industry", "Figma": "Design Tools", "Anthropic": "Claude",
    "Notion": "Productivity", "JPMorganChase": "Financial Technology", "Comcast": "Connectivity",
    "IGN": "Video Games", "Eurogamer": "Video Games", "PC Gamer": "Video Games", "Polygon": "Video Games",
    "9to5Mac": "Mobile Phones", "9to5Google": "Mobile Phones",
    "Android Authority": "Mobile Phones", "Android Police": "Mobile Phones", "MacRumors": "Mobile Phones",
    "The Verge": "Tech Industry", "TechCrunch": "Tech Industry",
    "Tom's Hardware": "Computer Hardware", "XDA Developers": "Mobile Phones",
    "Engadget": "Tech Industry", "Gizmodo": "Tech Industry",
    "TechSpot": "Computer Hardware", "NotebookCheck": "Upcoming Tech",
    "Ars Technica": "Tech Industry", "MIT Technology Review": "Artificial Intelligence",
    "Wired": "Tech Industry", "Hugging Face Blog": "Artificial Intelligence",
    "Mistral AI": "Artificial Intelligence", "Cohere": "Artificial Intelligence",
    "Netflix TechBlog": "Developer Tools", "Discord Engineering": "Developer Tools",
    "Uber Engineering": "Developer Tools", "Intel": "Computer Hardware",
    "Qualcomm": "Computer Hardware", "ARM": "Computer Hardware",
    "VideoCardz": "Computer Hardware", "ServeTheHome": "Computer Hardware",
    "Nintendo": "Video Games", "Steam News": "Video Games", "VGC": "Video Games",
    "Gematsu": "Video Games", "GamesRadar+": "Video Games",
    "Variety": "Film and Streaming", "The Hollywood Reporter": "Film and Streaming",
    "Deadline": "Film and Streaming", "Collider": "Film and Streaming", "Netflix Tudum": "Film and Streaming",
    "Pragmatic Engineer": "Tech Careers", "Stack Overflow Blog": "Tech Careers",
    "Levels.fyi": "Tech Careers", "ISRO": "Space Programs",
    "Inc42": "Tech Industry", "Entrackr": "Tech Industry",
    # Structured API sources
    "GitHub Top 100": "Developer Tools", "Hugging Face Top 100": "Artificial Intelligence",
    "arXiv AI Papers": "AI Research", "Steam Charts": "Video Games",
    "Product Hunt": "New Technology", "Hacker News": "Developer Tools",
    "CISA Security": "Cybersecurity", "Spaceflight News": "Space Programs",
}


REQUIRES_TECH_MATCH = frozenset({
    "Amazon", "Comcast", "IBM", "The Verge", "TechCrunch", "Engadget", "Gizmodo", "Polygon", "IGN",
    "Wired", "Inc42", "Entrackr",
})


NEWSROOM_PATHS = {
    "Figma": r"^/blog/[^/]+/?$",
    "Anthropic": r"^/news/[^/]+/?$",
    "Notion": r"^/blog/[^/]+/?$",
    "JPMorganChase": r"^/about/technology/blog/[^/]+/?$",
    "Comcast": r"^/(?:press/releases|stories|news-information/news-feed)/.+$",
    "Mistral AI": r"^/news/[^/]+/?$",
    "Cohere": r"^/blog/[^/]+/?$",
    "Nintendo": r"^/us/whatsnew/[^/]+/?$",
    "Netflix Tudum": r"^/tudum/articles/[^/]+/?$",
    "ISRO": r"^/[^/]+\.html$",
}


MAX_NEWSROOM_ARTICLES = 6


# Explicit publisher host exceptions (official feed/blog host pairs).
PUBLISHER_HOSTS = {
    "deepmind.google": ("deepmind.google", "blog.google"),
    "www.macrumors.com": ("www.macrumors.com", "feeds.macrumors.com"),
    "arstechnica.com": ("arstechnica.com", "feeds.arstechnica.com"),
    "github.com": ("github.com", "api.github.com", "raw.githubusercontent.com"),
    "huggingface.co": ("huggingface.co", "cdn-thumbnails.huggingface.co"),
    "arxiv.org": ("arxiv.org", "export.arxiv.org"),
    "store.steampowered.com": ("store.steampowered.com", "api.steampowered.com"),
}


RUMOR_SOFT_SOURCES = frozenset({"MacRumors", "VideoCardz"})


SOURCE_EMOJIS = {
    "OpenAI": "⚡", "NVIDIA": "⚙️", "Google AI": "🧠", "AMD": "🚀", "Microsoft Research": "🔬",
    "Apple": "📱", "Meta": "🌐", "Microsoft": "💻", "Xbox": "🎮", "PlayStation": "🎮",
    "Samsung": "📱", "Google Devices": "📱", "NASA": "🚀", "Amazon": "📦", "AWS": "☁️",
    "AWS Machine Learning": "🤖", "Google DeepMind": "🧠", "GitHub": "🧑‍💻", "Cloudflare": "🛡️",
    "Cisco": "📡", "Salesforce": "💼", "Stripe": "💳", "Mozilla": "🦊", "IBM": "🖥️",
    "Figma": "🎨", "Anthropic": "✨", "Notion": "📝", "JPMorganChase": "🏦", "Comcast": "📡",
    "IGN": "🎮", "Eurogamer": "🎮", "PC Gamer": "🕹️", "Polygon": "🎮",
    "9to5Mac": "🍎", "9to5Google": "📱", "Android Authority": "📱", "Android Police": "📱",
    "MacRumors": "👀", "The Verge": "⚡", "TechCrunch": "🚀", "Tom's Hardware": "⚙️",
    "XDA Developers": "📱", "Engadget": "🔌", "Gizmodo": "🛰️", "TechSpot": "🖥️",
    "NotebookCheck": "🔮",
    "Ars Technica": "🔬", "MIT Technology Review": "🧠", "Wired": "⚡",
    "Hugging Face Blog": "🤗", "Mistral AI": "🌪️", "Cohere": "🧬",
    "Netflix TechBlog": "🎬", "Discord Engineering": "💬", "Uber Engineering": "🚗",
    "Intel": "⚙️", "Qualcomm": "📡", "ARM": "🔧", "VideoCardz": "🎛️", "ServeTheHome": "🖥️",
    "Nintendo": "🍄", "Steam News": "🎮", "VGC": "🎮", "Gematsu": "🕹️", "GamesRadar+": "🎮",
    "Variety": "🎬", "The Hollywood Reporter": "🎥", "Deadline": "🎞️", "Collider": "🍿", "Netflix Tudum": "🎬",
    "Pragmatic Engineer": "💼", "Stack Overflow Blog": "🧑‍💻", "Levels.fyi": "📈",
    "ISRO": "🚀", "Inc42": "🇮🇳", "Entrackr": "🚀",
    "GitHub Top 100": "⭐", "Hugging Face Top 100": "🤗",
    "arXiv AI Papers": "📄", "Steam Charts": "🏆", "Product Hunt": "🐱",
    "Hacker News": "🟠", "CISA Security": "🚨", "Spaceflight News": "🛰️",
}
