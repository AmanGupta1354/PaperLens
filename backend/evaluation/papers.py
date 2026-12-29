"""Invented papers and the mistakes planted in them.

Each paper is sound as written. Every mistake is a small edit, and `told` describes what a finding
has to say to count as finding it.
"""

from dataclasses import dataclass, field

from tests.sample_paper import SOUND as FLOODS
from tests.sample_paper import TITLE as FLOODS_TITLE
from tests.sample_paper import with_changes


@dataclass(frozen=True)
class Mistake:
    kind: str
    # The review checks that may report it. Two checks can notice the same mistake, and the app keeps one.
    checks: tuple[str, ...]
    # Has to match the finding's type, problem or quoted line.
    told: str
    # True when `told` can't mean anything else, such as "Table 5". Otherwise the finding has to quote the planted text.
    anywhere: bool = False
    changes: dict[str, str] = field(default_factory=dict)
    # Sections and tables to take out.
    without: tuple[str, ...] = ()


@dataclass(frozen=True)
class Paper:
    key: str
    title: str
    content: list
    # Two flawed copies, so the mistakes don't crowd each other out.
    copies: tuple[tuple[Mistake, ...], ...]
    # True when reviews of this paper led to changes in the prompts or checks.
    used_in_development: bool = False

    def flawed(self, mistakes: tuple[Mistake, ...]) -> list:
        changes = {old: new for mistake in mistakes for old, new in mistake.changes.items()}
        return with_changes(self.content, changes, tuple(name for mistake in mistakes for name in mistake.without))


NO_LIMITATIONS = r"limitation"
UNCITED = r"\[5\]"
NO_SPREAD = r"may be chance|no repeated runs|single run|one run|trained (?:\w+ ){0,3}once|only once|seed"
TOO_BROAD = r"every|always|any |all |general|broad|beyond|overstat|absolute"

FLOOD_PAPER = Paper(
    key="floods", title=FLOODS_TITLE, content=FLOODS, used_in_development=True,
    copies=(
        (
            Mistake("Number differs from the table", ("numbers", "clarity", "claims"), r"6\.1", anywhere=True, changes={
                "GaugeNet reaches a mean depth error of 6.8 cm, against": "GaugeNet reaches a mean depth error of 6.1 cm, against"}),
            Mistake("Citation without a reference", ("references",), r"\[9\]", anywhere=True, changes={
                "Graph networks have been applied to rivers [4], but": "Graph networks have been applied to rivers [4, 9], but"}),
            Mistake("Tuned on the test data", ("methodology", "claims"), r"test (?:storms|set|data)|leak|tun", changes={
                "We chose all settings on the validation storms and never used the test storms for tuning.":
                "We tried forty settings and kept the one with the lowest error on the 2022 test storms."}),
            Mistake("Undefined abbreviation", ("clarity",), r"TWI", anywhere=True, changes={
                "Elevation and pipe width are edge features.": "Elevation, pipe width and the TWI are edge features."}),
            Mistake("No limitations", ("sections", "claims"), NO_LIMITATIONS, without=("6 Limitations",)),
        ),
        (
            Mistake("Table that doesn't exist", ("numbers", "references", "clarity"), r"Table 5", anywhere=True, changes={
                "We focus on the first hour": "Table 5 lists all sensors. We focus on the first hour"}),
            Mistake("Reference never cited", ("references",), UNCITED, anywhere=True, changes={
                "Hydrology Letters, 2021.": "Hydrology Letters, 2021.\n[5] S. Lund. Storm drains and their upkeep. Urban Works, 2015."}),
            Mistake("Results from a single run", ("methodology", "claims"), NO_SPREAD, anywhere=True, changes={
                "We trained every model five times with different random seeds and report the mean. The standard deviation was "
                "below 0.2 cm for every model.": "We trained every model once."}),
            Mistake("Claim far beyond the evidence", ("claims", "clarity"), TOO_BROAD, changes={
                "Testing it in other climates is the next step.":
                "GaugeNet will always outperform physical models and works in every city in the world."}),
            Mistake("Contradiction", ("clarity", "numbers", "methodology"), r"\b40\b", anywhere=True, changes={
                "so that signals travel downhill as water does.":
                "so that signals travel downhill as water does. The network is trained for 40 epochs."}),
            Mistake("No ablation study", ("methodology",), r"ablation",
                    changes={"a new model, a public set of 1,240 storms and a study of which model parts matter": "a new model and a public set of 1,240 storms"},
                    without=("5.1 Ablation Study", "Table 2")),
        ),
    ),
)

TICKETS = [
    ("Abstract", "Support teams still sort thousands of customer tickets by hand. We present TicketSort, which trains a "
     "small classifier on top of a frozen language model and adds the product name as a second input. On 48,000 tickets "
     "from two companies it reaches a mean macro F1 of 84.2, against 79.5 for a linear model on word counts. A fully "
     "trained language model scores 84.5, but takes about nine times as long to train."),
    ("1 Introduction", "A ticket that reaches the wrong team waits longer for an answer. Large language models sort text "
     "well, but training one takes hardware that small support teams do not have [1]. This paper asks how close a frozen "
     "model can come when only a small classifier is trained. We contribute the TicketSort model, a comparison with a fully "
     "trained model on tickets from two companies, and a study of what each input adds."),
    ("2 Related Work", "Linear models on word counts remain a strong baseline for sorting text [2]. Fully trained language "
     "models improve on them when enough labels exist [1, 3]. Earlier work on frozen models used news and reviews [4]. "
     "Tickets are shorter and full of product names, which is why we add the product name as an input."),
    ("3 Method", "TicketSort passes the ticket through a frozen language model with 66 million weights and averages its last "
     "layer into one vector. The product name is mapped to a second vector of 32 numbers. Both vectors go into a classifier "
     "with one hidden layer of 256 units, which predicts one of 12 topics. Only the product vector and the classifier are trained."),
    ("3.1 Training", "We minimise cross-entropy with the Adam optimiser and a learning rate of 0.001 for 20 epochs. Rare "
     "topics get a higher weight in the loss, in proportion to how rare they are. We chose all settings on the validation "
     "tickets and used the test tickets only once, for the final scores. We trained every model five times with different "
     "random seeds and report the mean. The standard deviation was at most 0.3 points. Code and settings are public."),
    ("4 Data", "Two software companies gave us 24,000 tickets each, written in English between 2020 and 2023. Their support "
     "staff had labelled each ticket with one of 12 topics. Customers agreed to research use, and we removed names and "
     "addresses. We use 36,000 tickets for training, 6,000 for validation and 6,000 for testing. We split by customer, so no "
     "customer appears in two sets."),
    ("5 Results", "We report macro F1, because the largest topic holds 31% of the tickets and accuracy would hide mistakes on "
     "the rare ones. Table 1 compares TicketSort with a linear model on word counts [2] and with the same language model after "
     "full training [3]. TicketSort reaches a mean macro F1 of 84.2, against 79.5 for the linear model. The fully trained model "
     "is slightly better at 84.5. Training took 11 minutes for TicketSort and 96 minutes for the fully trained model on the "
     "same graphics card."),
    (None, ["Table 1: Macro F1 on the test tickets", ["Model", "Firm A", "Firm B", "Mean"], ["Word counts", "78.1", "80.9", "79.5"],
            ["TicketSort", "83.4", "85.0", "84.2"], ["Fully trained", "83.6", "85.4", "84.5"]]),
    ("5.1 Ablation Study", "Table 2 shows what each part of TicketSort adds. Without the product name the mean score falls from "
     "84.2 to 82.6. Without the higher weight for rare topics it falls to 81.9. Both parts help, and the weights help more."),
    (None, ["Table 2: Mean macro F1 without one part", ["Variant", "Mean", "Change"], ["Full model", "84.2", "0.0"],
            ["No product name", "82.6", "-1.6"], ["No topic weights", "81.9", "-2.3"]]),
    ("6 Limitations", "Both companies sell software and all tickets are in English, so the scores may differ in other trades and "
     "languages. The labels come from support staff and we did not measure how often they disagree. TicketSort also needs a "
     "product name with each ticket."),
    ("7 Conclusion", "On tickets from two software companies, a frozen language model with a small classifier came within 0.3 "
     "points of a fully trained one and trained in about a ninth of the time. Tickets in other languages are the next step."),
    ("References", "[1] D. Aldane and P. Reuss. The cost of training language models. Computing Practice, 2021.\n"
     "[2] K. Moreau. Word counts as a baseline for sorting text. Text Methods, 2015.\n"
     "[3] H. Lindqvist et al. Full training of language models for short text. Language Systems, 2020.\n"
     "[4] T. Abara. Frozen language models for news and reviews. Text Methods, 2022."),
]

TICKET_PAPER = Paper(
    key="tickets", title="Sorting support tickets with a small classifier on a frozen language model", content=TICKETS, used_in_development=True,
    copies=(
        (
            Mistake("Number differs from the table", ("numbers", "clarity", "claims"), r"86\.2", anywhere=True, changes={
                "TicketSort reaches a mean macro F1 of 84.2, against": "TicketSort reaches a mean macro F1 of 86.2, against"}),
            Mistake("Citation without a reference", ("references",), r"\[7\]", anywhere=True, changes={
                "used news and reviews [4]": "used news and reviews [4, 7]"}),
            Mistake("Test data in training", ("methodology", "claims"), r"split|leak|both sets|cop(?:y|ie)|duplicat", changes={
                "We split by customer, so no customer appears in two sets.":
                "Before splitting, we copied the tickets of rare topics ten times to balance the data. We then split all tickets at random."}),
            Mistake("Undefined abbreviation", ("clarity",), r"RQM", anywhere=True, changes={
                "which predicts one of 12 topics.": "which predicts one of 12 topics. Tickets with a low RQM are skipped."}),
            Mistake("No limitations", ("sections", "claims"), NO_LIMITATIONS, without=("6 Limitations",)),
        ),
        (
            Mistake("Table that doesn't exist", ("numbers", "references", "clarity"), r"Table 4", anywhere=True, changes={
                "Customers agreed to research use": "Table 4 lists the topics. Customers agreed to research use"}),
            Mistake("Reference never cited", ("references",), UNCITED, anywhere=True, changes={
                "Text Methods, 2022.": "Text Methods, 2022.\n[5] J. Whitlock. A history of the help desk. Office Studies, 2009."}),
            Mistake("Results from a single run", ("methodology", "claims"), NO_SPREAD, anywhere=True, changes={
                "We trained every model five times with different random seeds and report the mean. The standard deviation was at "
                "most 0.3 points.": "We trained every model once."}),
            Mistake("Claim far beyond the evidence", ("claims", "clarity"), TOO_BROAD, changes={
                "Tickets in other languages are the next step.":
                "TicketSort therefore works for every company, every language and every kind of text."}),
            Mistake("Contradiction", ("clarity", "methodology", "claims"), r"all weights|update", anywhere=True, changes={
                "We minimise cross-entropy": "We update all weights of the language model during training. We minimise cross-entropy"}),
            Mistake("No ablation study", ("methodology",), r"ablation",
                    changes={"two companies, and a study of what each input adds.": "two companies, and our code."},
                    without=("5.1 Ablation Study", "Table 2")),
        ),
    ),
)

LECTURES = [
    ("Abstract", "Many universities now post recorded lectures, but students often stop watching long videos. We tested whether "
     "shorter videos and quiz questions help students remember a lecture. We randomly assigned 212 first-year students to one "
     "long video, three short videos, or three short videos with quiz questions. One week later, the quiz group scored 13.4 of 20 "
     "on a test, against 11.2 for the long video. Short videos without questions made no clear difference."),
    ("1 Introduction", "Students who miss a lecture often rely on its recording. Watching drops off sharply after the first "
     "minutes of long videos [1], and answering questions is known to help memory [2]. It is less clear whether shorter videos "
     "help by themselves, or only when questions are added. We ask both questions in one experiment with first-year students, and "
     "we measure what they remember after a week."),
    ("2 Related Work", "Studies of viewing data link shorter videos to more complete viewing [1], but they do not measure "
     "learning. Laboratory studies show that recalling facts strengthens memory more than reading them again [2, 3]. One "
     "classroom study combined videos and questions [4], but it had no group with short videos alone."),
    ("3 Method", "We ran an experiment with three groups. The first group watched one video of 45 minutes. The second group "
     "watched the same lecture cut into three videos of 15 minutes. The third group watched the three videos and answered four "
     "quiz questions after each one. The lecture was an introduction to plate tectonics, spoken by the same teacher in all groups."),
    ("3.1 Participants", "We invited all first-year students of two universities who had not taken a geology course. Of these, "
     "212 took part and gave written consent. A computer assigned them at random to the long video (71), the short videos (70) "
     "or the short videos with questions (71). The ethics boards of both universities approved the study."),
    ("3.2 Measures and Analysis", "One week after watching, all students took the same test of 20 multiple-choice questions. None "
     "of the test questions appeared in the quizzes. Staff who scored the tests did not know the groups. We compared groups with "
     "an analysis of variance, then compared pairs with Tukey's correction for multiple tests. We registered the plan before "
     "collecting data, and the data and materials are public."),
    ("4 Results", "Table 1 shows the test scores. The group with short videos and questions scored 13.4, which is 2.2 points more "
     "than the group with the long video (95% confidence interval 1.0 to 3.4, p < 0.001). The group with short videos alone scored "
     "11.6, and its difference from the long video was not significant (p = 0.71). All 212 students took the test. Table 2 shows "
     "that more students finished the short videos than the long one."),
    (None, ["Table 1: Test score after one week, out of 20", ["Group", "Students", "Mean", "SD"], ["Long video", "71", "11.2", "3.1"],
            ["Short videos", "70", "11.6", "3.0"], ["Short with quiz", "71", "13.4", "2.9"]]),
    (None, ["Table 2: Students who finished all videos", ["Group", "Finished", "Share"], ["Long video", "52", "73%"],
            ["Short videos", "62", "89%"], ["Short with quiz", "65", "92%"]]),
    ("5 Discussion", "Students with short videos finished them more often, but did not remember more unless they also answered "
     "questions. This suggests that the questions, rather than the length of the videos, made the difference in our study. We had "
     "no group with a long video and questions, so we cannot say whether questions would help long videos as much."),
    ("6 Limitations", "We tested one lecture on one subject, and only first-year students at two universities. We measured memory "
     "after one week, so we do not know how long the gain lasts. The multiple-choice test measures recall and not deeper skills."),
    ("7 Conclusion", "In this experiment, adding quiz questions to short lecture videos raised test scores after one week. "
     "Cutting the video without adding questions did not. Teachers who record lectures could start by adding a few questions."),
    ("References", "[1] B. Castellan and Y. Noor. When viewers leave lecture videos. Learning Online, 2016.\n"
     "[2] F. Adeyemi. Recall practice and long-term memory. Memory Research, 2011.\n"
     "[3] G. Sorel and M. Tan. Rereading against recall. Memory Research, 2014.\n"
     "[4] P. Virtanen. Questions inside classroom videos. Teaching Practice, 2019."),
]

LECTURE_PAPER = Paper(
    key="lectures", title="Short videos and quiz questions in first-year lectures: a randomised experiment", content=LECTURES, used_in_development=True,
    copies=(
        (
            Mistake("Number differs from the table", ("numbers", "clarity", "claims"), r"14\.3", anywhere=True, changes={
                "The group with short videos and questions scored 13.4,": "The group with short videos and questions scored 14.3,"}),
            Mistake("Citation without a reference", ("references",), r"\[8\]", anywhere=True, changes={
                "combined videos and questions [4]": "combined videos and questions [4, 8]"}),
            Mistake("Groups weren't random", ("methodology", "claims", "clarity"), r"random|assign|chose|self-select|own group|bias", changes={
                "We randomly assigned 212 first-year students to": "We compared 212 first-year students who watched",
                "A computer assigned them at random to": "The students chose their own group:"}),
            Mistake("Undefined abbreviation", ("clarity",), r"CLT", anywhere=True, changes={
                "This suggests that the questions,": "In line with CLT, this suggests that the questions,"}),
            Mistake("No limitations", ("sections", "claims"), NO_LIMITATIONS, changes={
                " We had no group with a long video and questions, so we cannot say whether questions would help long videos as much.": ""},
                without=("6 Limitations",)),
        ),
        (
            Mistake("Table that doesn't exist", ("numbers", "references", "clarity"), r"Table 6", anywhere=True, changes={
                "The ethics boards": "Table 6 lists their ages. The ethics boards"}),
            Mistake("Reference never cited", ("references",), UNCITED, anywhere=True, changes={
                "Teaching Practice, 2019.": "Teaching Practice, 2019.\n[5] R. Halloran. Designing lecture halls. Campus Building, 2007."}),
            Mistake("Result without evidence", ("claims",), r".", changes={
                "Teachers who record lectures could start by adding a few questions.":
                "Quiz questions also halved the number of students who dropped out of their degree."}),
            Mistake("Claim far beyond the evidence", ("claims", "clarity"), TOO_BROAD, changes={
                "In this experiment, adding quiz questions to short lecture videos raised test scores after one week.":
                "Adding quiz questions to videos improves learning for all students in every subject."}),
            Mistake("Contradiction", ("clarity", "methodology", "numbers", "claims"), r"one day|day after|next day", anywhere=True, changes={
                "The lecture was an introduction to plate tectonics,":
                "The memory test took place one day after watching. The lecture was an introduction to plate tectonics,"}),
            Mistake("No related work", ("sections",), r"related work", changes={
                # Keeps these two references cited, so only the section is missing.
                "made the difference in our study.": "made the difference in our study, as earlier work would predict [3, 4]."},
                without=("2 Related Work",)),
        ),
    ),
)

# Written after the last change to the review. If a review of it ever leads to a change, set
# used_in_development and write a new paper, or its numbers stop meaning anything.
ROOFS = [
    ("Abstract", "Classrooms under metal roofs get very hot before the rains. We tested whether white reflective paint on the "
     "roof cools them. We chose 12 of 24 schools at random and painted their roofs, and left the other 12 as they were. From April "
     "to June, painted schools had a mean classroom temperature of 31.9 degrees at 14:00, against 33.6 in unpainted schools. The "
     "paint cost less than one percent of a school's yearly budget."),
    ("1 Introduction", "Heat makes it harder for pupils to concentrate [1]. Many schools in dry regions have metal roofs and no "
     "money for air conditioning. Reflective paint is cheap and needs no electricity, but it has mostly been tested on single "
     "houses [2]. We ask how much it cools ordinary classrooms in a whole hot season, and whether the effect fades as the paint "
     "gets dirty."),
    ("2 Related Work", "Tests on single houses found that reflective roofs lower the indoor temperature by one to three degrees "
     "[2]. Simulations expect less in rooms with open windows [3]. Paint loses part of its reflection as dust settles on it [4]. "
     "None of these studies compared painted and unpainted schools over a season."),
    ("3 Method", "We worked with 24 public schools in one dry district. All have one floor, a metal roof and open windows. A "
     "computer picked 12 schools at random, and we painted their roofs with two layers of white paint in the last week of March. "
     "The other 12 schools were painted after the study ended. No school changed anything else about its buildings during the study."),
    ("3.1 Measurements", "We placed one temperature sensor in each of three classrooms per school, at the height of a seated "
     "pupil and away from the sun. The sensors recorded the temperature every ten minutes from April to June. We use the value at "
     "14:00 on school days, when rooms are hottest. We checked all sensors against a reference thermometer before and after the study."),
    ("3.2 Analysis", "We averaged the three classrooms, so each school counts once. We compared the two groups with a t-test on "
     "the school means. In March, before painting, the groups were alike, with 29.0 degrees in the schools to be painted and 29.1 in "
     "the others. We wrote down this plan before the first measurement, and the data and code are public."),
    ("4 Results", "Table 1 shows the classroom temperatures. Painted schools had a mean of 31.9 degrees, which is 1.7 degrees less "
     "than unpainted schools (95% confidence interval 1.2 to 2.2, p < 0.001). The difference was 1.3 degrees in April and 1.9 in "
     "both May and June. No sensor failed, and all 24 schools stayed in the study. Table 2 shows the temperature of the roof "
     "itself. The painted roofs were 15.3 degrees cooler than the unpainted ones in the first week and 13.4 degrees cooler in week 12."),
    (None, ["Table 1: Classroom temperature at 14:00, in degrees Celsius", ["Schools", "April", "May", "June", "Mean"],
            ["Unpainted", "31.2", "34.2", "35.4", "33.6"], ["Painted", "29.9", "32.3", "33.5", "31.9"]]),
    (None, ["Table 2: Roof temperature at 14:00, in degrees Celsius", ["Schools", "Week 1", "Week 12"],
            ["Unpainted", "58.4", "61.0"], ["Painted", "43.1", "47.6"]]),
    ("5 Discussion", "The cooling of 1.7 degrees lies within the range found in single houses. The roofs lost some of their "
     "advantage by week 12, which fits earlier work on dust. The rooms did not lose it, perhaps because May and June had more "
     "hours of sun."),
    ("6 Limitations", "We studied one dry district and one hot season, so the effect may be smaller in cloudy or humid places. We "
     "did not measure humidity or how pupils felt. We also do not know how the paint performs after its first three months."),
    ("7 Conclusion", "In 24 schools in one dry district, white roof paint lowered the classroom temperature at 14:00 by 1.7 degrees "
     "over one hot season. A longer study should show how often the roofs need new paint."),
    ("References", "[1] L. Okonjo. Heat and attention in the classroom. School Health, 2017.\n"
     "[2] M. Farrugia and S. Iyer. White roofs on small houses. Building Climate, 2014.\n"
     "[3] E. Halvorsen. Simulating reflective roofs with open windows. Building Climate, 2018.\n"
     "[4] R. Quispe et al. Dust on reflective paint. Surface Studies, 2020."),
]

ROOF_PAPER = Paper(
    key="roofs", title="White roof paint and classroom temperature: a field experiment in 24 schools", content=ROOFS,
    copies=(
        (
            Mistake("Number differs from the table", ("numbers", "clarity", "claims"), r"30\.9", anywhere=True, changes={
                "Painted schools had a mean of 31.9 degrees,": "Painted schools had a mean of 30.9 degrees,"}),
            Mistake("Citation without a reference", ("references",), r"\[6\]", anywhere=True, changes={
                "with open windows [3]": "with open windows [3, 6]"}),
            Mistake("Unfair comparison", ("methodology", "claims"), r"\bfans?\b", anywhere=True, changes={
                "No school changed anything else about its buildings during the study.":
                "The painted schools also got new ceiling fans in the same week."}),
            Mistake("Undefined abbreviation", ("clarity",), r"\bTSR\b", anywhere=True, changes={
                "with two layers of white paint in": "with two layers of white paint with a high TSR in"}),
            Mistake("No limitations", ("sections", "claims"), NO_LIMITATIONS, without=("6 Limitations",)),
        ),
        (
            Mistake("Table that doesn't exist", ("numbers", "references", "clarity"), r"Table 3", anywhere=True, changes={
                "All have one floor,": "Table 3 lists the schools. All have one floor,"}),
            Mistake("Reference never cited", ("references",), UNCITED, anywhere=True, changes={
                "Surface Studies, 2020.": "Surface Studies, 2020.\n[5] C. Bramwell. The history of the village school. Rural Life, 2003."}),
            Mistake("Result without evidence", ("claims",), r".", changes={
                "A longer study should show how often the roofs need new paint.":
                "The cooler rooms also raised the pupils' exam results."}),
            Mistake("Claim far beyond the evidence", ("claims", "clarity"), TOO_BROAD, changes={
                "The cooling of 1.7 degrees lies within the range found in single houses.":
                "White paint cools every type of building in every climate."}),
            Mistake("Contradiction", ("clarity", "methodology", "numbers", "claims"), r"once an hour|hourly|ten minutes", anywhere=True, changes={
                "No sensor failed,": "Each sensor recorded the temperature once an hour. No sensor failed,"}),
            Mistake("No related work", ("sections",), r"related work", changes={
                # Keeps these two references cited, so only the section is missing.
                "which fits earlier work on dust.": "which fits earlier work on dust and open windows [3, 4]."},
                without=("2 Related Work",)),
        ),
    ),
)

PAPERS = (FLOOD_PAPER, TICKET_PAPER, LECTURE_PAPER, ROOF_PAPER)
