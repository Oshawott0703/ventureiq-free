"""Plain-English Privacy Policy and Terms of Service for VentureIQ.

The wording lives here, away from app.py, so it is easy to read and edit. Numbers that
the app also uses (prices, free packs, cookie length, saved chat messages) are passed in
by app.py, so these pages cannot drift out of date when you change them.

IMPORTANT: this is a draft written from a template, not legal advice. Read it, change
anything that is not true for you, and consider having a parent, guardian or adviser look it
over. The choices you should confirm are listed at the bottom of this file.
"""
from __future__ import annotations


def _aud(amount) -> str:
    """A dollar amount that Markdown shows as plain text (an unescaped $ can turn into maths)."""
    return f"\\${amount}"


def privacy_markdown(
    operator: str,
    contact: str,
    updated: str,
    cookie_name: str,
    cookie_days: int,
    max_chat_messages: int,
) -> str:
    return f"""*Last updated: {updated}*

This page explains what information VentureIQ collects, why we collect it, who we share it with, and the choices you have. We've tried to keep it short and in plain English. In this policy, "we" and "us" mean {operator}. You can contact us at {contact}.

## 1. What we collect

**Your account.** When you sign up or sign in we receive your email address. If you sign in with Google, GitHub or Discord, we also receive the basic details they share, such as your name or profile picture and an account ID. If you sign up with an email and password, your password is handled by our sign-in provider (Supabase) and stored in scrambled form. We never see it.

**Your work.** When you are signed in, we save what you create and type so it is there when you come back: the details you enter for a Starter Pack or Custom Content Pack and the packs we generate, your sales entries, and your most recent chat messages (up to {max_chat_messages}).

**Pack counts.** How many free and paid packs you have used or bought.

**Payments.** Paid packs are paid for through Stripe. We never see or store your card details. Stripe tells us that you paid, and we receive the email you paid with. The payment link includes your account ID and email so we can match the payment to your account.

**A sign-in cookie.** After you sign in we save a small cookie called `{cookie_name}` in your browser so you stay signed in if you refresh the page. It contains a sign-in token (not your password) and lasts up to {cookie_days} days. Signing out deletes it.

**Technical information.** Our hosting and database providers (see section 4) may record technical details such as your IP address, browser type and the times of your visits, to keep the service running and secure. VentureIQ does not show ads and does not add its own analytics or tracking tools.

## 2. How we use it

- To run VentureIQ: sign you in, save and show your work, count your free packs, and handle payments.
- To keep the service secure and to stop misuse.
- To contact you about your account or a payment. We don't send marketing emails. If that ever changes, we'll ask you first.

We don't sell your personal information. VentureIQ's assistant and pack builder use built-in rules and templates. They don't send your work to an AI service.

## 3. Web search

The assistant has an optional **Search the web** switch. When it's on, the words of your question are sent to public search engines, and our server reads the pages that come back so it can write an overview. Please don't put private or sensitive information in a search. Those search engines have their own privacy policies. If you leave the switch off, your questions are not sent to search engines.

## 4. Who we share it with

We use these companies to run VentureIQ. They handle information for us, only as needed to provide their service:

- **Supabase**: sign-in and our database (where your account and saved work are stored).
- **Streamlit Community Cloud**: hosts the app.
- **Google, GitHub or Discord**: only if you choose to sign in with them.
- **Stripe**: processes payments.
- **Public search engines**: only if you use web search (see section 3).

We may also share information if the law requires it, or to protect people's safety or our rights. We don't share your information with advertisers.

## 5. Where it's stored

Our providers may store and process information on servers outside Australia, including in the United States.

## 6. How long we keep it

We keep your account and saved work until you ask us to delete it. We may keep payment records for as long as the law requires.

## 7. Your choices

- **Keep a copy.** You can download your packs and sales records from inside the app.
- **Sign out.** Signing out removes the sign-in cookie from your browser.
- **Delete your account and work.** Email us at {contact} from the address you signed up with. We'll delete your account and saved work within 30 days, except payment records we have to keep.
- **See or correct your information.** Email us and we'll help.
- **Complaints.** Tell us first and we'll try to fix it. If you're still not happy, in Australia you can contact the Office of the Australian Information Commissioner (oaic.gov.au).

## 8. Keeping information safe

Sign-in is handled by Supabase, and our database is set up so each person can only read and change their own saved work. No online service is perfectly secure, so please don't enter sensitive information. In particular, don't put real customer details or payment details into the Sales Tracker, which is for fictional test entries only.

## 9. Children

VentureIQ is not for children under 13, and you must be at least 13 to create an account. If you are under 18, please talk to a parent or guardian before you use VentureIQ, especially before buying anything. If we find out we have collected information from a child under 13, we will delete it.

## 10. Changes

We may update this page. We'll change the date at the top, and tell signed-in users in the app if the changes are important.

## 11. Contact

Questions or requests: {contact}.
"""


def terms_markdown(
    operator: str,
    contact: str,
    updated: str,
    free_starter: int,
    starter_price: int,
    free_custom: int,
    custom_price: int,
) -> str:
    return f"""*Last updated: {updated}*

These terms are the agreement between you and {operator} ("we", "us") for using VentureIQ. By creating an account or using VentureIQ you agree to them and to our Privacy Policy. If you don't agree, please don't use VentureIQ.

## 1. Who can use VentureIQ

- You must be at least 13.
- If you are under 18, you need a parent or guardian's permission to use VentureIQ and to buy anything.
- Give accurate information, keep your sign-in secure, and tell us if you think someone else has used your account. You're responsible for what happens on your account.

## 2. What VentureIQ is (and isn't)

VentureIQ helps you plan social media content. The Free Edition uses built-in templates and rules, not live trend data or AI-generated research. Everything it creates is a **starting draft**.

- Review and personalise every draft, and check all facts and details before you share or publish anything.
- Get permission before using customer content or testimonials, and follow each platform's rules.
- We don't promise any sales, followers or other results.
- The business, marketing and pricing guidance is general information. It isn't professional legal, financial or tax advice.

## 3. Free and paid packs

- Every account gets {free_starter} free Starter Packs and {free_custom} free Custom Content Packs.
- After that, each extra Starter Pack costs {_aud(starter_price)} and each extra Custom Content Pack costs {_aud(custom_price)}. Prices are in Australian dollars (AUD).
- A pack is counted each time you create one, including when you create another for the same business.
- Payments are taken by Stripe. When your payment is confirmed, we add a pack credit to your account. This can take a little while.
- Pack credits have no cash value and can't be transferred to someone else.
- Please don't make extra accounts to get more free packs.
- We may change the free limits or prices in future. A change doesn't affect packs you have already paid for.
- Your most recent pack of each kind is saved in your account so you can download it again. Download any pack you want to keep for the long term.

**If something goes wrong.** If you're charged but don't get your pack credit, or you're charged twice, email us at {contact} within 14 days and we'll fix it or refund you.

**Australian Consumer Law.** Our services come with guarantees that can't be excluded under the Australian Consumer Law. You're entitled to a replacement or refund for a major failure, and to compensation for other reasonably foreseeable loss or damage. Nothing in these terms limits those rights.

## 4. Your content

- You own what you put into VentureIQ and the packs you create. You may use packs you create for your own business or for your clients.
- You give us permission to store and process your content only so we can run VentureIQ for you.
- You're responsible for your content. Don't enter anything unlawful, harmful, or that you don't have the right to use.
- Don't enter real customer personal details, payment details or other sensitive information. The Sales Tracker is for fictional test entries only.

## 5. Using VentureIQ properly

Please don't:

- break the law, or use VentureIQ to spam, harass, deceive or harm anyone;
- try to get around the free limits, security or sign-in;
- access other people's accounts or information;
- overload, scrape or interfere with the service.

We may suspend or close accounts that break these rules.

## 6. Our content

The VentureIQ app, its templates, design and code belong to us or our licensors. Please don't copy, resell or share the app, or the blank planner templates, as your own.

## 7. Availability and changes

We try to keep VentureIQ working, but we can't promise it will always be available or free of errors. We may change, pause or stop features, including the free packs. Please download anything you want to keep, because saved work could be lost.

## 8. Limits on our responsibility

To the extent the law allows, VentureIQ is provided "as is", and we aren't responsible for indirect or consequential loss, lost profits or lost data. Our total responsibility to you for anything connected with VentureIQ is limited to the amount you paid us in the 12 months before the problem. This doesn't limit any rights you have under the Australian Consumer Law or other laws that can't be excluded.

## 9. Ending your account

You can stop using VentureIQ at any time, and you can ask us to delete your account (see the Privacy Policy). We may suspend or close your account if you break these terms.

## 10. Changes to these terms

We may update these terms. We'll change the date at the top, and tell signed-in users in the app if the changes are important. If you keep using VentureIQ after a change, you accept the updated terms.

## 11. Governing law

These terms are governed by the laws of Australia.

## 12. Contact

Questions: {contact}.
"""


# CHOICES for you to confirm (search this file for the wording and change it if it is not right):
#   * Minimum age 13, and under-18s need a parent or guardian's permission  (Terms 1, Privacy 9)
#   * Refund rule: "within 14 days we'll fix it or refund you"                (Terms 3)
#   * Deleting an account "within 30 days" of a request                        (Privacy 7)
#   * "We don't send marketing emails", "no ads", "we don't sell your data"    (Privacy 1, 2, 4)
#   * The 12-month cap on our responsibility                                   (Terms 8)
#   * "Please don't make extra accounts to get more free packs"                (Terms 3)
#   * Governing law is "Australia": you may want to name your state            (Terms 11)
