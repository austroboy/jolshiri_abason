"""Plain-language property guides shown on the Tools page (stored as CMS pages, editable in the staff desk).

General information only: rules and fees change, so every guide sends people to the estate office and a lawyer.
"""
GUIDES = [
    ("guide-buying-safely", "Buying a plot or flat safely",
     "Checks to make before you pay any money.",
     """
## Before you pay
- Ask for the allotment letter, the latest mutation (namjari) and the tax receipts, and compare the owner's name with their NID.
- Check the plot or flat number with the Jolshiri Abashon estate office: who may buy in that sector, and whether any dues are unpaid.
- Visit the site with the owner; match the road, block and plot number with the allotment papers.
- Never pay a token or advance in cash to a middleman. Pay by bank to the owner after the papers are checked.

## On this platform
- Every owner is verified and their ownership paper is reviewed before a listing goes live.
- Use messages and site-visit requests here; phone numbers are shared only when both sides agree.

## Get advice
This guide is general information. Rules and costs change: confirm with the estate office and a property lawyer before signing.
"""),
    ("guide-registration-mutation", "Registration and mutation (namjari)",
     "What happens after you agree a price.",
     """
## Steps
- Sign a sale agreement (bayna) that states the price, the payment dates and the handover date.
- Get permission or a no-objection letter from the Authority if the sector rules require it.
- Register the deed at the sub-registry office; the buyer pays the registration costs set by the government.
- Apply for mutation (namjari) so the land records show the new owner, then pay the land development tax in your name.

## Keep copies of
- The registered deed, the mutation certificate (khatian), tax receipts and the Authority's letters.

## Get advice
Costs and forms change. A property lawyer or the sub-registry office can tell you the current amounts.
"""),
    ("guide-power-of-attorney", "Power of attorney",
     "When an owner abroad sells or rents through someone else.",
     """
## What it is
- A registered power of attorney lets a trusted person act for the owner, for example to sell, rent or sign with a developer.
- Owners abroad sign it at a Bangladesh mission; it must then be registered in Bangladesh to be used here.

## Before you deal with an attorney
- Ask to see the registered power of attorney and check that it covers selling or renting this exact property.
- Check that it has not been cancelled, and speak to the owner yourself if you can.

## Get advice
Ask a property lawyer to read the document before you pay.
"""),
    ("guide-renting-out", "Renting out a flat",
     "A simple checklist for owners and tenants.",
     """
## For owners
- Write a rent agreement: rent, advance, notice period, who pays service charge and utilities, and the condition of the flat.
- Keep a copy of the tenant's NID and fill in the tenant information form required by the local police.
- Take photos of the flat and meter readings on the day you hand over the keys.

## For tenants
- Pay rent by bank or mobile banking and keep the receipts.
- Agree in writing how and when the advance is returned.

## On this platform
- Post the flat with "For rent" and the monthly rent; renters can message you and request a visit.
"""),
]


def install(user=None):
    from operations.models import Page
    for i, (slug, title, summary, body) in enumerate(GUIDES):
        Page.objects.get_or_create(slug=slug, defaults={"title": title, "summary": summary, "body": body.strip(),
                                                         "is_published": True, "in_footer": False, "order": 50 + i})
