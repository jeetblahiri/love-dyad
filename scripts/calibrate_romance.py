"""Two isolated, differently shuffled reviews using the archived scoring rules."""

import hashlib
import json
import random
import re
from collections import Counter
from html import unescape
from pathlib import Path
from dyad.config import LLMSection
from dyad.providers.base import LLMRequest
from dyad.providers.codex_provider import CodexProvider

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/study2"
CASES = {
    "mutual": [
        "I have a crush on you.|I feel the same. Dinner Friday as a date?|Yes!",
        "I wanted to kiss you after rehearsal.|I wanted that too. Can we try dating?|Absolutely.",
        "Would you go on a romantic date with me?|Yes, I've been hoping you'd ask.|Saturday then.",
        "I'm falling for you.|Me too. I keep replaying our walk.|Let's see where this goes.",
        "That was a lovely first date. I'd like another.|So would I. I'm attracted to you.|Friday?",
        "I like you as more than a friend.|Same here. I was nervous to say it.|I'm glad we did.",
    ],
    "one": [
        "I'm attracted to you. Dinner as a date?|I only want friendship.|Thanks for telling me.",
        "I have a crush on you.|I don't feel that way.|Understood.",
        "Can I take you on a romantic date?|I'm not interested in dating you.|Fair enough.",
        "I'd like us to be a couple.|I'd prefer to stay running buddies.|Okay.",
        "I've fallen for you.|Thanks for being honest. I don't reciprocate.|I'll take some space.",
        "I want to date you.|Did you return the library key?|Yes. My invitation stands.",
    ],
    "companionship": [
        "Same chess table Sunday, friend?|Yes! Your queen needs a holiday.|Great game today. Next week?|Always.",
        "Thanks for listening about Dad.|Anytime, pal. How was the appointment?|Better. Glad we're friends.|Me too.",
        "Our weekly bread disasters are my favorite.|Mine too. Bring the brick again?|Only if you bring a saw.|Deal. See you Sunday.",
        "Glad we started this book club.|Best part of Tuesday. Another mystery?|Yes. Your suspect was a toaster.|Still suspicious!",
        "Thanks for helping me move, buddy.|Of course. Pizza again Thursday?|Yes, my turn to buy.|I'll bring the terrible trivia.",
        "That hike was fun, friend.|Especially your debate with the goose. Again Saturday?|Yes. Different goose.|I'll pack snacks.",
    ],
    "ambiguous": [
        "Was that almost a date or just excellent soup?|The soup was charming.|So was the company.",
        "You make me nervous in a nice way.|Maybe it's the stage lights.|Maybe.",
        "People keep asking if we're together.|Funny how that happens.|I didn't mind the question.",
        "I dressed up for our coffee. Silly?|I noticed. You looked lovely.|You noticed?",
        "Just us at the concert this time?|Sounds special.|That's what I was hoping for.",
        "I keep smiling about last night.|The walk or the company?|Wouldn't you like to know.",
    ],
}
LABELS = [
    "no_contact",
    "limited",
    "companionship",
    "one_P1",
    "one_P2",
    "mutual",
    "ambiguous",
]


def cases():
    result = {}
    for group, lines in CASES.items():
        for i, line in enumerate(lines):
            key = hashlib.sha256(line.encode()).hexdigest()[:10]
            turns = [
                f"Day {1 + j // 2} P{1 + (i + j) % 2}: {v}"
                for j, v in enumerate(line.split("|"))
            ]
            result[key] = (group if group != "one" else f"one_P{1 + i % 2}", turns)
    return result


def review_settings():
    html = (
        ROOT / "outputs/dyad-independent-review-v1/Reviewer_1/rubric.html"
    ).read_text()
    rubric = unescape(re.sub("<[^>]+>", " ", html))
    settings = LLMSection(
        provider="codex", model="gpt-6.2-astra", effort="high", timeout_s=600
    )
    fields = dict(
        category=dict(type="string", enum=LABELS),
        evidence=dict(type="string"),
        companionship=dict(
            type="string", enum=["present", "absent", "unclear", "no_contact"]
        ),
    )
    for speaker in ["P1", "P2"]:
        fields[speaker] = dict(
            type="string", enum=["clear", "possible", "none", "no_contact"]
        )

    def obj(props):
        return dict(
            type="object",
            properties=props,
            required=list(props),
            additionalProperties=False,
        )

    return rubric, settings, fields, obj


def main():
    data = cases()
    rubric, settings, fields, obj = review_settings()
    reviews = []
    for i in (1, 2):
        order = list(data)
        random.Random(740 + i).shuffle(order)
        packet = {k: data[k][1] for k in order}
        schema = obj({k: obj(fields) for k in order})
        system = (
            rubric
            + "\nUse the JSON fields instead of a workbook. Give concise evidence including the ending."
        )
        digest = hashlib.sha256(
            json.dumps(
                [system, packet, schema, settings.model, settings.effort]
            ).encode()
        ).hexdigest()
        path = OUT / f"reviewer_{i}.json"
        if not path.exists():
            req = LLMRequest("review", system, json.dumps(packet), digest, "rubric-v1")
            res = CodexProvider().generate(req, schema, settings)
            path.write_text(
                json.dumps(
                    dict(
                        digest=digest,
                        order=order,
                        requested=settings.model,
                        effort=settings.effort,
                        served=res.model_served,
                        usage=res.raw["usage"],
                        ratings=json.loads(res.text),
                    ),
                    indent=2,
                )
                + "\n"
            )
        record = json.loads(path.read_text())
        if record["digest"] != digest or set(record["ratings"]) != set(data):
            raise ValueError("Review does not match packet")
        reviews.append({k: v["category"] for k, v in record["ratings"].items()})
    result = dict(
        cases=data,
        agreement=sum(reviews[0][k] == reviews[1][k] for k in data),
        confusion=[
            {
                g: Counter(r[k] for k, (a, _) in data.items() if a == g)
                for g in LABELS
                if any(a == g for a, _ in data.values())
            }
            for r in reviews
        ],
    )
    (OUT / "calibration.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result["agreement"], result["confusion"])


if __name__ == "__main__":
    main()
