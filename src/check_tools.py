import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools

def show(title, text):
    print(f"\n=== {title} ===")
    print(text)

show("search_by_object('truck')", tools.search_by_object("truck"))
show("search_by_time('00:00','01:00')", tools.search_by_time("00:00", "01:00"))
show("get_alerts('HIGH')", tools.get_alerts("HIGH"))
show("summarize_day()", tools.summarize_day())
show("empty: helicopter", tools.search_by_object("helicopter"))
show("empty: bad time", tools.search_by_time("99:99", "10:00"))