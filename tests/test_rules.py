"""Real titles and what should happen to them. Run: python tests/test_rules.py
When a wrong video gets onto the site, add its title here first, then fix the rule."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import rules, store
from match import Matcher

YES, NO = "approve", "not approved"
CASES = [
    # (tier, minutes, expected, title)
    ("news", 13, YES, "Dario Amodei: The 60 Minutes Interview"),
    ("news", 4, YES, "Palantir's Alex Karp: There shouldn't be one AI model to rule the world"),
    ("news", 4, YES, "Microsoft founder Bill Gates on Elon Musk: There's no feud"),
    ("news", 5, YES, "Databricks CEO Ali Ghodsi weighs in on potential IPO: 'We will be public'"),
    ("news", 5, YES, "Anthropic CEO Dario Amodei on how he thinks about AI risk and safety"),
    ("news", 59, YES, "Alex Karp on the Future of AI | Deirdre Bosa Live"),
    ("news", 26, YES, "Josh Harris on Billion-Dollar Sports Deals and the Evolution of Team Ownership"),
    ("news", 43, YES, "Bill Gates & Brad Gerstner: Trust, AI, & American Philanthropy - 12/11/26 | Audio Only"),
    ("news", 5, YES, "Oaktree's Howard Marks Remembers Warren Buffett"),
    ("news", 6, YES, "China is using economics as a WEAPON: Entrepreneur Palmer Luckey"),
    ("news", 9, YES, "Nvidia CEO Jensen Huang goes one-on-one with Jim Cramer"),
    ("news", 7, YES, "WATCH: Nvidia CEO Jensen Huang makes opening statement in Senate hearing"),
    ("news", 73, YES, "REPLAY: Nvidia CEO Jensen Huang testifies before US Congress • FRANCE 24 English"),
    ("news", 20, YES, "Watch CNBC's full interview with Citadel's Ken Griffin"),
    ("news", 31, NO, "Our hosts grade Jensen Huang's testimony"),
    ("news", 56, NO, "Senators Discuss Jensen Huang's Testimony"),
    ("news", 23, NO, "Recapping Nvidia CEO Jensen Huang's Senate testimony"),
    ("news", 12, NO, "Breaking down Jensen Huang's testimony about national security"),
    ("news", 13, NO, "Following Jensen Huang's testimony, lawmakers have more questions | 60 Minutes"),
    ("news", 11, NO, "Rep. Sarah Elfreth on NVIDIA CEO Jensen Huang's Testimony and Government Funding"),
    ("news", 5, NO, "Watch: Elizabeth Warren's opening remarks slamming Jensen Huang at Nvidia hearing"),
    ("news", 21, NO, "Elizabeth Warren Accuses Nvidia CEO Jensen Huang Of Misleading Americans At Senate Hearing | N18G"),
    ("news", 11, NO, "Jensen Huang 'bombed' Senate hearing, failed to rebuild trust: Former SEC chief"),
    ("news", 51, NO, "Jensen Huang Ends Closed Door Testimony"),
    ("news", 34, NO, "TRUMP CELEBREATES NEW YEAR 2027, Elon Musk Joins Mar-a-Lago’s 2027 NYE Gala | N18G"),
    ("news", 4, NO, "Jensen Huang to testify before the House Intelligence Committee: What you need to know"),
    ("news", 19, NO, "FOX Business reflects on the life and legacy of legendary investor Warren Buffett"),
    ("news", 9, NO, "David Sullivan: new sexual abuse allegations | BBC News"),
    ("news", 10, NO, "Warren Buffett — Harvard Rejected Him, The World Studied Him"),
    ("news", 6, NO, "PM Modi Meets Google CEO Sundar Pichai, Discusses India’s AI Ambitions And Google Investments"),
    ("news", 7, NO, "Sen. Gallego Questions Nvidia CEO Jensen Huang on Alice Huang's Alleged Ties to China"),
    ("news", 7, NO, "Jensen Huang testifies before House Intelligence Committee"),
    ("news", 3, NO, "Satoshi's 1.1 Million Bitcoins Untouched For Nearly 18 Years: Michael Saylor | Crypto Minutes"),
    ("news", 7, YES, "Nvidia CEO Jensen Huang Full Opening Statement"),
    ("show", 86, NO, "Jensen Huang Grilled By Senate | Cognition Raises $3BN at $78BN | Tesla–SpaceX Merger Off"),
    ("show", 62, NO, "The Problem Solver for Elon Musk, Jay-Z & Tom Brady | Alex Spiro"),
    ("show", 50, NO, "“Ink” Writer James Graham On Understanding Rupert Murdoch And The Origin of the Tabloid"),
    ("show", 39, YES, "A Conversation with Jensen Huang: Rebuilding Trust Through Action"),
    ("show", 49, YES, "Henry Kravis: What Makes a Good Private Equity Investment? | Podcast | In Good Company"),
    ("show", 67, YES, "The full Bill Gates interview: the AI risks no government is ready for | The Economist"),
    ("show", 8, YES, "Bill Gates: massive AI cyber attacks are inevitable | The Economist"),
    ("official", 9, YES, "Palantir CEO Alex Karp Opening Remarks | AIPCon 12"),
    ("official", 59, YES, "Reid Hoffman on How AI Will Reach the Rest of the Economy"),
    ("show", 30, NO, "Steve Jobs 2005 Stanford Commencement Address"),
    ("show", 45, NO, "Bill Gates interview at Harvard, 2013"),
]


def main():
    pool, by = store.people_pool()
    m = Matcher(pool)
    bad = 0
    for tier, minutes, want, title in CASES:
        sp, mentions, other = m.roles(title)
        status, people, why = rules.triage({"title": title, "duration": minutes * 60, "published": "2027-01-01T00:00:00Z"}, sp, [], tier, [],
                                           any(by[q].get("legend") for q, _ in sp), mentions, other, rules.died_cutoff([q for q, _ in sp], by),
                                           matcher=m, grace_year=2026)
        if (status == "approve") != (want == YES):
            bad += 1
            print(f"WRONG  {status}: {title}\n       {why}")
    print(f"{len(CASES) - bad} of {len(CASES)} right")
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
