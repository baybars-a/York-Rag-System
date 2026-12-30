"""Fictional North Jetty workshop rules. No university documents or LLM required."""

from policy_review.history import require
from policy_review.review import ARMS, Ledger, digest, outcome

RULE = "Trainees may book a bench with a supervisor."
EXCEPTION = "Bookings are suspended during maintenance."
OLD = "Bookings begin at 08:00."
NEW = "Bookings begin at 10:00."
STAMP = {"run": "fictional-demo", "snapshot": "jetty", "synthetic": True}
SAMPLES = {
    "population": "I am a visitor. May I reserve a bench?",
    "exception": "Can a trainee book during maintenance?",
    "date": "When can I book after the June change?",
    "obsolete": "Does the archived booking rule still apply?",
    "clarification": "Can I reserve a bench?",
    "alternate": "What are the booking requirements for a trainee?",
    "split": "Can I book a bench as a trainee?",
}


def fixture():
    pages = {}
    for name, content in {
        "guide": {"7": RULE + " " + EXCEPTION, "8": NEW},
        "handout": {"2": RULE + " " + EXCEPTION},
        "archive": {"7": RULE + " " + EXCEPTION, "8": OLD},
        "visitors": {"1": "Visitors may not book benches."},
    }.items():
        pages[name] = {"pages": content, "version": digest(content)}

    def source(file, page, quote):
        start = pages[file]["pages"][page].index(quote)
        return dict(
            file_name=file,
            page_number=int(page),
            start=start,
            end=start + len(quote),
            chunk_id=digest([file, page, start]),
            text_preview=quote,
            snapshot="jetty",
        )

    cases = []
    for key, question in SAMPLES.items():
        if key == "clarification":
            obj = dict(status="clarify", answer="Are you a trainee or a visitor?", sources=[])
        else:
            name = {"alternate": "handout", "obsolete": "archive", "date": "archive"}.get(
                key, "guide"
            )
            page = "8" if key == "date" else ("2" if key == "alternate" else "7")
            parts = [pages[name]["pages"][page]]
            if key == "exception":
                parts = [RULE]
            if key == "split":
                parts = [RULE, EXCEPTION]
            sources = [source(name, page, q) for q in parts]
            obj = dict(
                status="answer",
                answer="\n\n".join(f"[{i}] {s}" for i, s in enumerate(parts, 1)),
                sources=sources,
            )
        cases.append(
            dict(
                id=key,
                question=question,
                pool="manual",
                family="jetty",
                baseline=obj,
                candidate=obj,
                shared_ms=1,
                increment_ms=0,
            )
        )
    return Ledger(":memory:", STAMP.copy(), pages, cases)


def accept(book, actor, item, packet):
    require(
        book.stamp.get("synthetic") and book.stamp["run"] == "fictional-demo",
        "Demo cannot submit real reviews",
    )
    packet["attest"] = True
    return book.submit(item, actor, packet)


def approve(book):
    packet = book.packet("sources", "*", "fixture-owner")
    packet["response"] = dict(
        documents=list(book.pages), rationale="Fictional historical comparison"
    )
    accept(book, "fixture-owner", "*", packet)


def reference(book, item, actor="fixture-author"):
    packet = book.packet("reference", item, actor)
    ref = packet["response"]
    ref.update(
        state="frozen",
        intended="answer",
        population="trainees",
        effective_date="2026-06-01",
        alternatives=["guide", "handout"],
        exceptions=["No reservations during maintenance."],
        rationale="Fictional rules.",
    )

    def locate(file, page, quote):
        doc = book.pages[file]
        start = doc["pages"][page].index(quote)
        return dict(
            file=file,
            page=page,
            version=doc["version"],
            start=start,
            end=start + len(quote),
            quote=quote,
        )

    if item == "population":
        ref.update(population="visitors", alternatives=["visitors"], exceptions=[])
        q = book.pages["visitors"]["pages"]["1"]
        ref["clauses"]["eligibility"] = dict(requirement=q, locations=[locate("visitors", "1", q)])
    elif item == "date":
        ref.update(alternatives=["guide"], exceptions=[])
        ref["clauses"]["opening"] = dict(requirement=NEW, locations=[locate("guide", "8", NEW)])
    elif item == "clarification":
        ref.update(intended="clarify", population="unknown", missing_facts=["role"])
    else:
        for code, q in [("supervision", RULE), ("maintenance", EXCEPTION)]:
            ref["clauses"][code] = dict(
                requirement=q, locations=[locate("guide", "7", q), locate("handout", "2", q)]
            )
    return packet


def rate(book, item, actor, stage="rating"):
    packet = book.packet(stage, item, actor)
    for alias, j in packet["response"].items():
        shown = packet["evidence"]["variants"][alias]
        j["notes"] = "Fictional training example only."
        if shown["status"] == "clarify":
            j["appropriate_clarification"] = "yes"
            continue
        for e in j["excerpts"]:
            e.update(
                faithful="yes",
                current="no" if item in ("obsolete", "date") else "yes",
                applicable="no" if item == "population" else "yes",
            )
        for c, coverage in j["coverage"].items():
            clause = packet["evidence"]["reference"]["clauses"][c]["requirement"]
            ids = [i for i, s in enumerate(shown["sources"], 1) if clause in s["quote"]]
            coverage.update(covered="yes" if ids else "no", passages=ids)
        j.update(
            material_omission="yes" if item == "exception" else "no",
            contradiction="yes" if item == "date" else "no",
            unsupported_guidance="yes"
            if item in ("population", "date", "obsolete", "exception")
            else "no",
        )
    return packet


def walkthrough():
    book = fixture()
    approve(book)
    print("North Jetty workshop / synthetic, in memory only")
    for item in SAMPLES:
        accept(book, "fixture-author", item, reference(book, item))
        for actor in ("a", "b"):
            accept(book, actor, item, rate(book, item, actor))
        accept(book, "c", item, rate(book, item, "c", "adjudication"))
        event = book.latest("adjudication", item)
        for arm in ARMS:
            score = outcome(
                event["data"][arm], book.variants(item)[arm], book.reference(item)["data"]
            )
            require(
                score.get("complete")
                == (None if item == "clarification" else item in ("alternate", "split")),
                "Unexpected simulation",
            )
        require(book.resolution(item) is None, "Synthetic sign-off is forbidden")
        print(item, score)
    print("Seven scenarios, two simulated ratings each, zero human sign-offs.")
    book.close()
