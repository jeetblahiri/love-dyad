"""Content pools for fictional adult biographies.

Pools are deliberately *attachment-neutral*: family and personal histories contain no themes of
abandonment, neglect, loss of caregivers, betrayal or relationship trauma, because such content
would confound the attachment manipulation (docs/spec_review_and_improvements.md §3).
"""
from __future__ import annotations

FIRST_NAMES = {
    "woman": ["Amara", "Lena", "Sofia", "Priya", "Hana", "Maren", "Camila", "Noor", "Elise", "Ines", "Yara",
              "Talia", "Mei", "Freya", "Zainab", "Clara", "Aiko", "Rosa", "Leila", "Nadia", "Ingrid", "Ayesha"],
    "man": ["Daniel", "Mateo", "Arjun", "Kenji", "Tomas", "Elias", "Omar", "Felix", "Rafael", "Jonah", "Idris",
            "Luca", "Wei", "Henrik", "Samuel", "Kwame", "Nikolai", "Diego", "Ravi", "Anton", "Marcus", "Theo"],
    "nonbinary": ["Robin", "Sasha", "Kai", "Ari", "Rowan", "Quinn", "Noa", "Emery", "Sage", "Remy", "Jules", "Avery"],
}
SURNAMES = ["Okafor", "Lindqvist", "Moreau", "Nakamura", "Haddad", "Kowalski", "Fernandes", "Mensah", "Larsen",
            "Castillo", "Iyer", "Brennan", "Sato", "Vasquez", "Novak", "Achebe", "Rossi", "Chen", "Dubois",
            "Petrova", "Silva", "Mwangi", "Becker", "Ahmadi", "Kim", "O'Neill", "Duarte", "Yilmaz", "Varga", "Ito"]
PRONOUNS = {"woman": "she/her", "man": "he/him", "nonbinary": "they/them"}

# (occupation, schedule_type, education)
OCCUPATIONS = [
    ("high-school biology teacher", "standard", "master's degree in education"),
    ("UX researcher at a mid-sized software company", "standard", "master's degree in human-computer interaction"),
    ("emergency-room nurse", "shift", "bachelor's degree in nursing"),
    ("freelance illustrator", "flexible", "bachelor's degree in fine arts"),
    ("civil engineer at a transport consultancy", "standard", "master's degree in civil engineering"),
    ("PhD candidate in cognitive science", "academic", "master's degree in psychology"),
    ("sous-chef at a busy restaurant", "evening", "culinary school diploma"),
    ("public librarian", "standard", "master's degree in library science"),
    ("data analyst at a health nonprofit", "standard", "bachelor's degree in statistics"),
    ("physiotherapist in a community clinic", "standard", "doctorate in physical therapy"),
    ("documentary film editor", "flexible", "bachelor's degree in film studies"),
    ("museum educator", "standard", "bachelor's degree in art history"),
    ("software developer working remotely", "flexible", "bachelor's degree in computer science"),
    ("urban planner for the city council", "standard", "master's degree in urban planning"),
    ("music teacher and session violinist", "flexible", "conservatory degree in music performance"),
    ("lab technician in a materials-science lab", "standard", "bachelor's degree in chemistry"),
    ("bookshop manager", "standard", "bachelor's degree in comparative literature"),
    ("translator (Spanish, Portuguese, English)", "flexible", "master's degree in translation"),
    ("environmental consultant", "standard", "master's degree in environmental science"),
    ("paramedic", "shift", "paramedic certification and a bachelor's in biology"),
]
REGIONS = [
    "grew up in a mid-sized coastal town and moved to the city for university",
    "grew up in a large city and has lived there most of their life",
    "grew up in a farming region and moved to the city in their early twenties",
    "grew up in a university town where both parents worked",
    "grew up between two countries because of a parent's job, and settled in the city five years ago",
    "grew up in a quiet suburb and moved downtown after graduating",
    "grew up in a mountain town known for its winters",
    "grew up in a port city with a large immigrant community",
]
FAMILY = [
    "has one older sibling who lives nearby; parents are retired and live two hours away",
    "is the middle of three siblings; the family gets together for holidays",
    "is an only child; parents run a small bakery in their hometown",
    "has a younger sibling at university; parents both still work",
    "has two older siblings, one with young kids whom they enjoy visiting",
    "has a twin sibling in another city; they talk every couple of weeks",
    "has a large extended family that organizes a reunion every summer",
]
LIVING = [
    "lives alone in a small one-bedroom apartment",
    "shares a flat with a long-time friend",
    "lives with two flatmates in an old house",
    "lives alone with a cat in a top-floor apartment",
    "rents a studio close to work",
    "lives in a shared apartment with a roommate who works nights",
]
VALUES = ["honesty", "curiosity", "fairness", "craftsmanship", "kindness", "independence", "learning",
          "community", "creativity", "reliability", "humor", "justice", "beauty", "adventure", "calm"]
BELIEFS = [
    "believes people can change a lot over their lives",
    "is skeptical of grand theories and prefers concrete evidence",
    "thinks art says things that arguments cannot",
    "believes most people are doing their best with what they have",
    "thinks curiosity matters more than certainty",
    "believes good routines create freedom",
    "is unsure whether the self is stable or constantly rebuilt",
    "thinks disagreement is a sign of a good conversation",
]
HOBBIES = {
    "arts": ["watercolor painting", "pottery", "photography", "writing short fiction", "playing piano",
             "film photography", "printmaking", "singing in a community choir"],
    "active": ["trail running", "bouldering", "cycling", "swimming", "yoga", "hiking", "rowing", "salsa dancing"],
    "intellectual": ["reading philosophy", "chess", "learning Japanese", "astronomy", "podcasts about history",
                     "crossword puzzles", "birdwatching", "reading popular neuroscience"],
    "home": ["baking bread", "gardening on the balcony", "cooking elaborate dinners", "restoring old furniture",
             "keeping houseplants", "knitting", "home brewing", "board games"],
}
INTERESTS = ["consciousness", "psychology", "philosophy of mind", "jazz", "contemporary art", "poetry", "neuroscience",
             "urban design", "film", "linguistics", "ecology", "history of science", "music theory", "anthropology",
             "classic novels", "documentary cinema", "memory research", "creativity"]
DISLIKES = ["small talk at parties", "being late", "crowded supermarkets", "loud restaurants", "vague plans",
            "people interrupting", "early mornings", "long phone calls", "group chats that never end", "rushing"]
BOUNDARIES = [
    "doesn't answer messages during work hours unless urgent",
    "keeps Sunday mornings for themselves",
    "doesn't like talking about salary or money",
    "prefers not to discuss family health matters with new acquaintances",
    "needs a quiet hour after work before socializing",
    "doesn't do video calls late at night",
]
STRESSORS = ["deadlines piling up", "noisy neighbors", "uncertain job prospects", "a long commute",
             "money being tight this year", "a demanding manager", "too many commitments", "sleep being irregular"]
JOYS = ["a long walk with music", "a good book on a rainy day", "cooking for friends", "finishing a project",
        "live music", "early-morning swims", "museum afternoons", "deep conversations", "solving a hard problem"]
STRENGTHS = ["patient listener", "good at explaining things", "dependable", "funny in a dry way",
             "creative problem-solver", "organized", "generous with time", "calm in emergencies", "perceptive"]
VULNERABILITIES = ["tends to overcommit at work", "procrastinates on admin tasks", "gets irritable when tired",
                   "can be stubborn in arguments", "second-guesses career decisions", "loses track of time",
                   "is easily distracted", "dislikes asking for help with practical things"]
COMMITMENTS = ["volunteers at a food bank every other Saturday", "is training for a half-marathon",
               "takes an evening language class on Tuesdays", "helps a sibling with childcare on Thursdays",
               "plays in a recreational football league", "is renovating their apartment slowly",
               "is studying for a professional certification", "co-organizes a monthly book swap"]
FRIEND_NAMES = ["Maya", "Jonas", "Bea", "Sam", "Tariq", "Lotte", "Ruben", "Iris", "Malik", "Greta", "Paolo",
                "Hiro", "Ama", "Nell", "Oskar", "Lucia", "Femi", "Tess", "Viktor", "June"]
NPC_ROLES = ["close friend", "old university friend", "work friend", "sibling", "neighbor", "climbing partner"]

SHORT_GOALS = [
    "finish a personal project that has been stalled for months", "read two books this month",
    "get more regular sleep", "prepare a presentation for work", "save money for a trip",
    "learn a new recipe each week", "reorganize the apartment", "exercise three times a week",
    "submit an application for a course", "reconnect with an old friend", "practice an instrument daily",
]
LONG_GOALS = [
    "change careers into a more creative field within a few years", "write and publish a book",
    "move to a bigger apartment", "become an expert in their professional niche", "start a small side business",
    "run a marathon", "become fluent in another language", "build a close local community of friends",
    "complete a doctorate", "travel for several months",
]
