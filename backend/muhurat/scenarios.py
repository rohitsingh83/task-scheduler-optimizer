"""The sample plans."""
from .model import Person, Scenario, Task, read_people, read_tasks


def brief() -> Scenario:
    """The four tasks and two people from the project brief."""
    return Scenario(name="The brief's example", tasks=read_tasks(
        "task_id,duration_h,deadline_h,priority,skill,depends_on\n"
        "T1,4,24,3,backend,\nT2,6,32,2,frontend,T1\nT3,2,20,5,qa,T1\nT4,8,40,1,backend,\n"),
        people=read_people("res_id,skills,shift_start_h,shift_end_h,max_hours_per_day\n"
                           "R1,backend|qa,9,17,8\nR2,frontend,10,18,8\n"), slot=60)


def wedding() -> Scenario:
    """Two days of preparation, then the wedding. The pheras have a fixed muhurat: the last start
    that still ends by 21:00 on day 2. The family runs the errands, so everything competes for them."""
    H = lambda day, hour: day * 24 + hour
    P, T = Person, Task
    people = [
        P("chacha", ["host", "drive", "carry"], 8, 20, 12, "Mahesh chacha", 0, 2),
        P("ravi", ["drive", "carry", "sound"], 8, 19, 10, "Ravi", 0, 3),
        P("kiran", ["drive", "flowers", "carry"], 10, 19, 9, "Kiran", 0, 3),
        P("salim", ["tent", "carry"], 8, 18, 10, "Salim (tent)", 200, 3),
        P("bablu", ["tent", "carry"], 8, 18, 10, "Bablu (tent)", 200, 3),
        P("deepak", ["lights", "sound"], 10, 19, 9, "Deepak (lights)", 250, 3),
        P("bua", ["flowers"], 7, 16, 9, "Sunita bua", 0, 2),
        P("gopal", ["cook"], 7, 19, 12, "Gopal halwai", 250, 2),
        P("munna", ["cook", "carry"], 9, 19, 10, "Munna (kitchen)", 250, 2),
        P("shabnam", ["mehndi"], 10, 20, 10, "Shabnam (mehndi)", 300, 2),
        P("neha", ["photo"], 9, 21, 10, "Neha (photos)", 400, 2),
    ]
    t = []

    def add(i, name, h, due, prio, skills, after=(), place="", **more):
        t.append(T(i, h, due, prio, skills, list(after), name, place=place, **more))

    add("list", "Final guest list", 1, H(0, 10), 4, ["host"], place="Home")
    add("cards", "Hand out last cards", 6, H(0, 18), 2, ["drive"], ["list"], "Town", pause=True)
    add("sabzi", "Buy vegetables", 2, H(0, 13), 4, ["cook", "drive"], ["list"], "Mandi")
    add("lehenga", "Collect the lehenga", 1, H(0, 17), 5, ["drive"], (), "Town")
    add("sherwani", "Sherwani fitting", 1, H(1, 13), 4, ["drive"], (), "Town")
    add("jewel", "Bring the jewellery", 1, H(1, 14), 5, ["host", "drive"], (), "Town")
    add("tentin", "Unload the tent", 2, H(0, 12), 4, ["tent", "carry"], (), "Lawn")
    add("pandal", "Raise the big tent", 7, H(1, 11), 4, ["tent", "tent"], ["tentin"], "Lawn", pause=True)
    add("stage", "Build the stage", 4, H(1, 11), 3, ["tent"], ["pandal"], "Lawn", pause=True)
    add("mandap", "Build the mandap", 4, H(2, 11), 5, ["tent"], ["pandal"], "Lawn", pause=True)
    add("wiring", "Wire the lawn", 5, H(1, 14), 4, ["lights"], ["pandal"], "Lawn", pause=True)
    add("jhalar", "Fairy lights at home", 3, H(0, 19), 3, ["lights"], (), "Home")
    add("mithai", "Make mithai", 7, H(1, 14), 3, ["cook"], ["list"], "Kitchen", pause=True)
    add("boxes", "Pack mithai boxes", 3, H(1, 19), 2, ["carry"], ["mithai"], "Kitchen")
    add("mandi", "Buy flowers", 2, H(1, 10), 4, ["flowers", "drive"], (), "Mandi", earliest_h=H(1, 7))
    add("haldideco", "Decorate for haldi", 2, H(1, 13), 3, ["flowers"], ["mandi"], "Home")
    add("haldi", "Haldi", 2, H(1, 16), 5, ["host", "photo"], ["haldideco"], "Home", earliest_h=H(1, 11))
    add("mehndi", "Bride's mehndi", 6, H(1, 20), 5, ["mehndi"], ["haldi"], "Home")
    add("mehndi2", "Family mehndi", 5, H(2, 14), 2, ["mehndi"], ["haldi"], "Home")
    add("sangeet", "Sangeet", 3, H(1, 21), 4, ["sound", "photo"], ["haldi"], "Home", earliest_h=H(1, 18))
    add("speakers", "Set up sound", 2, H(2, 14), 3, ["sound"], ["wiring", "stage"], "Lawn")
    add("chairs", "Set out 300 chairs", 3, H(2, 10), 2, ["carry", "carry"], ["pandal"], "Lawn")
    add("guests", "Fetch guests from the station", 2, H(2, 11), 5, ["drive"], (), "Station", earliest_h=H(2, 9))
    add("pandit", "Bring pandit ji", 1, H(2, 17), 5, ["drive"], (), "Town", earliest_h=H(2, 14))
    add("ice", "Fetch ice and paneer", 1, H(2, 14), 3, ["drive"], (), "Mandi", earliest_h=H(2, 9))
    add("prep", "Cut and grind", 5, H(2, 11), 4, ["cook"], ["sabzi"], "Kitchen", pause=True)
    add("dinner", "Cook dinner for 300", 7, H(2, 18.5), 5, ["cook"], ["prep"], "Kitchen", earliest_h=H(2, 7))
    add("deco", "Flowers on the mandap", 4, H(2, 15), 5, ["flowers"], ["mandap", "mandi"], "Lawn")
    add("gate", "Flowers on the gate", 3, H(2, 16), 3, ["flowers"], ["pandal", "mandi"], "Lawn")
    add("varmala", "String the varmala", 1, H(2, 15), 4, ["flowers"], ["mandi"], "Home")
    add("lights", "Test all lights", 1, H(2, 17), 4, ["lights"], ["wiring", "deco"], "Lawn")
    add("counter", "Lay the food counters", 1, H(2, 19), 4, ["cook", "carry"], ["dinner", "chairs"], "Lawn")
    add("baraat", "Baraat arrives", 1, H(2, 18), 5, ["host", "photo"], ["gate", "speakers", "guests"], "Lawn",
        earliest_h=H(2, 17))
    add("phera", "Pheras", 2, H(2, 21), 5, ["host", "photo"], ["baraat", "lights", "varmala", "pandit", "jewel"], "Lawn",
        hard=True, earliest_h=H(2, 18))
    places = ["Home", "Town", "Mandi", "Lawn", "Kitchen", "Station"]
    travel = {f"{a}|{b}": 0.5 for i, a in enumerate(places) for b in places[i + 1:]}
    travel.update({"Mandi|Home": 1, "Home|Mandi": 1, "Mandi|Lawn": 1, "Lawn|Station": 1, "Town|Station": 1})
    travel.pop("Mandi|Home")
    return Scenario(name="A wedding in three days", tasks=t, people=people, start_date="2027-02-12",
                    horizon_days=4, travel=travel)


def sprint() -> Scenario:
    """Two weeks of a small software team."""
    H = lambda day, hour: day * 24 + hour
    def P(i, name, skills, a, b, rate, **more):
        return Person(i, skills, a, b, 7, name, rate, breaks=[[13, 14]], days_off=more.pop("off", []) + [5, 6, 12, 13], **more)
    people = [
        P("asha", "Asha", ["backend", "devops"], 9, 18, 900, overtime_h=2),
        P("imran", "Imran", ["backend"], 10, 19, 700, overtime_h=2, off=[3]),
        P("meera", "Meera", ["frontend", "design"], 9, 18, 750, overtime_h=1),
        P("joel", "Joel", ["frontend"], 11, 20, 650, overtime_h=2),
        P("tara", "Tara", ["qa"], 10, 19, 550, overtime_h=2, off=[8]),
        P("dev", "Devansh", ["mobile", "frontend"], 10, 19, 800, overtime_h=2),
    ]
    rows = [
        ("spec", "Agree on the scope", 2, H(0, 13), 5, "backend|frontend", ""),
        ("db", "Design the tables", 5, H(1, 18), 4, "backend", "spec"),
        ("ui", "Draw the screens", 8, H(2, 13), 4, "design", "spec"),
        ("auth", "Sign-in with OTP", 8, H(3, 18), 5, "backend", "db"),
        ("api", "Order API", 12, H(4, 18), 5, "backend", "db"),
        ("pay", "UPI payments", 10, H(7, 18), 5, "backend", "api|auth"),
        ("kit", "Button and form kit", 6, H(3, 18), 3, "frontend", "ui"),
        ("home", "Home screen", 7, H(4, 18), 3, "frontend", "kit"),
        ("cart", "Cart and checkout", 10, H(8, 13), 4, "frontend", "kit|api"),
        ("app", "Android app shell", 9, H(4, 18), 3, "mobile", "ui"),
        ("push", "Push messages", 6, H(8, 18), 2, "mobile", "app|auth"),
        ("track", "Live order tracking", 9, H(9, 13), 3, "mobile", "app|api"),
        ("ci", "Build pipeline", 4, H(2, 18), 3, "devops", "spec"),
        ("stage", "Staging server", 5, H(4, 18), 4, "devops", "ci|db"),
        ("plan", "Write test cases", 5, H(3, 18), 3, "qa", "spec"),
        ("t1", "Test sign-in", 3, H(7, 13), 4, "qa", "auth|stage|plan"),
        ("t2", "Test payments", 6, H(9, 13), 5, "qa", "pay|cart"),
        ("t3", "Test the Android app", 5, H(9, 18), 3, "qa", "track|push"),
        ("load", "Load test", 4, H(9, 18), 3, "devops", "pay|stage"),
        ("fix", "Fix what testing finds", 6, H(10, 18), 4, "backend|frontend", "t2"),
        ("help", "Help pages", 4, H(10, 18), 1, "frontend", "home"),
        ("sec", "Security review", 3, H(9, 18), 5, "backend", "pay"),
        ("demo", "Demo to the client", 1, H(10, 18), 5, "backend|design", "t2|cart"),
        ("live", "Go live", 2, H(11, 18), 5, "devops|qa", "fix|t3|load|sec"),
    ]
    tasks = [Task(i, h, due, pr, s.split("|"), d.split("|") if d else [], n, pause=h > 2) for i, n, h, due, pr, s, d in rows]
    return Scenario(name="An app launch in two weeks", tasks=tasks, people=people, start_date="2027-01-18", slot=60)


def repairs() -> Scenario:
    """A day and a half of air conditioner repairs. The way between customers matters here."""
    H = lambda day, hour: day * 24 + hour
    people = [
        Person("suresh", ["split", "gas"], 9, 18, 9, "Suresh", 220, 3),
        Person("wasim", ["split", "window"], 10, 19, 9, "Wasim", 190, 2),
        Person("pooja", ["gas", "wiring"], 9, 17, 8, "Pooja", 240, 3),
        Person("harish", ["window", "wiring", "helper"], 8, 17, 9, "Harish", 150, 3),
    ]
    jobs = [("Dwarka", "Split AC not cooling", 1.5, H(0, 12), 4, "split"), ("Dwarka", "Refill gas", 1, H(0, 13), 3, "gas"),
            ("Rohini", "Install split AC", 2.5, H(0, 14), 5, "split|helper"), ("Rohini", "Window AC noise", 1, H(0, 17), 2, "window"),
            ("Saket", "Burnt wiring", 1.5, H(0, 11), 5, "wiring"), ("Saket", "Service two window ACs", 2, H(0, 18), 2, "window"),
            ("Saket", "Gas leak", 1.5, H(0, 13), 5, "gas"), ("Noida", "Office split AC", 2, H(0, 15), 4, "split"),
            ("Noida", "New power point", 1, H(0, 14), 3, "wiring"), ("Noida", "Refill gas in four units", 3, H(0, 18), 4, "gas"),
            ("Dwarka", "Window AC trips the fuse", 1.5, H(0, 16), 3, "wiring"), ("Rohini", "Yearly service", 2, H(1, 13), 1, "split"),
            ("Saket", "Move a split AC", 3, H(1, 12), 3, "split|helper"), ("Dwarka", "Service at the clinic", 1.5, H(1, 11), 5, "window")]
    tasks = [Task(f"J{n}", h, due, pr, s.split("|"), [], f"{name}", place=place)
             for n, (place, name, h, due, pr, s) in enumerate(jobs, 1)]
    far = {"Dwarka|Rohini": 1, "Dwarka|Saket": 1, "Dwarka|Noida": 1.5, "Rohini|Saket": 1.5, "Rohini|Noida": 1.5, "Saket|Noida": 1}
    return Scenario(name="AC repairs across Delhi", tasks=tasks, people=people, start_date="2027-04-20", travel=far)


SAMPLES = {"wedding": wedding, "sprint": sprint, "repairs": repairs, "brief": brief}
