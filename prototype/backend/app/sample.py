"""Illustrative persona used for the demo. Not a real person."""
from .models import Anchor, Graph, Thread

RITIKA = Graph(
    owner="Ritika",
    threads=[
        Thread(id="home", kind="support", label="Ma & Papa", who="Ma & Papa", amount=12000, period="month", years=15,
           source="Main har mahine ghar pe 12 hazaar bhejti hoon 15 saal tak"),
        Thread(id="fees", kind="commitment", label="Aarav’s fees", who="Aarav", amount=120000, period="year", years=3,
           source="fees 1.2 lakh per year hai"),
        Thread(id="loan", kind="liability", label="Education loan", outstanding=600000, co_borrower="Papa",
           source="mera 6 lakh ka education loan hai jisme papa co-applicant hain"),
        Thread(id="final", kind="final", label="Final expenses", amount=100000),
        Thread(id="dream", kind="dream", label="Own flat by 2032", amount=0),
    ],
    anchors=[
        Anchor(id="group", kind="group_cover", label="Employer group cover", amount=1000000, ends_on_job_change=True),
        Anchor(id="savings", kind="savings", label="Savings I'd count", amount=150000),
    ],
)

RITIKA_STORY = ("Main har mahine ghar pe 12 hazaar bhejti hoon 15 saal tak, bhai ka engineering ka second year hai "
                "aur fees 1.2 lakh per year hai, mera 6 lakh ka education loan hai jisme papa co-applicant hain. "
                "Company se 10 lakh ka group cover hai, savings 1.5 lakh hai.")
