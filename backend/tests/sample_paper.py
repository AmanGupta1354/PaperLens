"""Builds small PDFs for the tests. All text is invented."""

from pathlib import Path

import pymupdf

TITLE = "Forecasting street flooding from a handful of rain gauges"
RUNNING_HEADER = "Preprint. Under review."

# (heading or None, text) pairs, in reading order.
CONTENT = [
    ("Abstract", "City drainage models need dense rainfall data, yet most cities run fewer than ten gauges. "
     "Forecasts therefore miss the short, local storms that cause most street flooding. We present GaugeNet, a graph "
     "network that predicts street depth from sparse gauges. It cuts mean depth error from 11.2 cm to 6.8 cm."),
    ("1 Introduction", "Street flooding damages homes and blocks ambulances. Existing models assume a gauge every "
     "square kilometre, which few cities can afford. This paper asks whether the shape of the streets can make up for "
     "missing rain data. Our contributions are a new model, a public set of storms and a study of gauge placement. "
     "We focus on the first hour of a storm because warnings issued later rarely help residents move to safety."),
    ("2 Related Work", "Physical models solve the shallow water equations [1]. Data-driven models learn from past "
     "storms [2, 3] but need many sensors. Graph networks have been applied to rivers [4], not to streets."),
    ("3 Method", "GaugeNet represents each street junction as a node and each street as an edge. Elevation and pipe "
     "width are edge features. Rain readings enter at gauge nodes and spread by message passing over eight layers. The "
     "key idea is to scale each message by the slope of the street, so that water-like signals travel downhill."),
    ("3.1 Training", "We minimise mean squared depth error with the Adam optimiser for 60 epochs. The learning rate "
     "is 0.001 and the batch size is 32. All hyperparameters were chosen on the validation storms."),
    ("4 Dataset", "We use 1,240 storm events recorded in three cities between 2014 and 2022. Each event includes "
     "depth readings from roadside sensors every five minutes. We hold out the 2022 storms for testing and use the "
     "2021 storms for validation. The remaining 902 storms are used for training."),
    ("5 Results", "Table 1 compares GaugeNet with the drainage model now in use. Our network cuts mean depth error "
     "from 11.2 cm to 6.8 cm on the held-out storms. The gain is largest in the first hour, where error falls by half. "
     "Removing the slope term raises the error to 8.9 cm, which shows that the term matters."),
    ("6 Limitations", "We did not test cities below sea level, where tides as well as rain drive flooding. The model "
     "also needs an accurate elevation map, and it was trained on storms from temperate climates only."),
    ("7 Conclusion", "Street shape can partly replace missing rain gauges. GaugeNet gives useful warnings with as "
     "few as four gauges, and it runs in under a second on a laptop."),
    ("References", "[1] A. Marsh and P. Dell. Shallow water solvers for cities. 2009.\n"
     "[2] R. Okafor. Learning from storms. 2017.\n[3] L. Brandt et al. Sensor-rich flood models. 2019.\n"
     "[4] M. Ito. River graphs. 2021."),
]


TABLE_1 = [
    "Table 1: Mean depth error in cm on the 2022 test storms",
    ["Model", "City A", "City B", "Mean"],
    ["Drainage model", "10.4", "12.0", "11.2"],
    ["Random forest", "9.1", "10.3", "9.7"],
    ["GaugeNet", "6.3", "7.3", "6.8"],
]
TABLE_2 = [
    "Table 2: Effect of removing one part of GaugeNet",
    ["Variant", "Mean", "Change"],
    ["Full model", "6.8", "0.0"],
    ["No slope term", "8.9", "2.1"],
    ["No pipe width", "7.6", "0.8"],
]

# A sound paper: a reviewer should find little to say about it.
SOUND = [
    ("Abstract", "City drainage models need dense rainfall data, yet most cities run fewer than ten gauges. We present "
     "GaugeNet, a graph network that predicts street depth from sparse gauges. On storms from two cities it cuts mean "
     "depth error from 11.2 cm to 6.8 cm compared with the drainage model now in use."),
    ("1 Introduction", "Street flooding damages homes and blocks ambulances. Existing models assume a gauge every "
     "square kilometre, which few cities can afford [1]. This paper asks whether the shape of the streets can make up "
     "for missing rain data. We contribute a new model, a public set of 1,240 storms and a study of which model parts "
     "matter. We focus on the first hour of a storm, because later warnings rarely help residents move to safety."),
    ("2 Related Work", "Physical models solve the shallow water equations [1]. Data-driven models learn from past "
     "storms but need many sensors [2, 3]. Graph networks have been applied to rivers [4], but we know of no earlier "
     "work that applies them to streets."),
    ("3 Method", "GaugeNet represents each street junction as a node and each street as an edge. Elevation and pipe "
     "width are edge features. Rain readings enter at gauge nodes and spread by message passing over eight layers. We "
     "scale each message by the slope of the street, so that signals travel downhill as water does."),
    ("3.1 Training", "We minimise mean squared depth error with the Adam optimiser for 60 epochs. The learning rate "
     "is 0.001 and the batch size is 32. We chose all settings on the validation storms and never used the test storms "
     "for tuning. We trained every model five times with different random seeds and report the mean. The standard "
     "deviation was below 0.2 cm for every model. Code, settings and data are public."),
    ("4 Dataset", "We use 1,240 storm events recorded in two cities between 2014 and 2022. Each event includes depth "
     "readings from roadside sensors every five minutes. We split the data by year, so no storm appears in two sets. "
     "The 902 storms before 2021 are used for training, the 2021 storms for validation and the 2022 storms for testing."),
    ("5 Results", "Table 1 compares GaugeNet with the drainage model now in use and with a random forest trained on "
     "the same storms [2]. GaugeNet reaches a mean depth error of 6.8 cm, against 11.2 cm for the drainage model and "
     "9.7 cm for the random forest. We report mean depth error because emergency services plan by water depth."),
    (None, TABLE_1),
    ("5.1 Ablation Study", "Table 2 shows what each part of GaugeNet contributes. Removing the slope term raises the "
     "mean error from 6.8 cm to 8.9 cm. Removing pipe width raises it to 7.6 cm, so both parts help."),
    (None, TABLE_2),
    ("6 Limitations", "We tested two cities with temperate climates, so results may differ elsewhere. We did not test "
     "cities below sea level, where tides as well as rain drive flooding. The model also needs an accurate elevation map."),
    ("7 Conclusion", "In the two cities we studied, street shape partly made up for missing rain gauges. GaugeNet had "
     "a lower depth error than the drainage model and the random forest on the 2022 storms. Testing it in other "
     "climates is the next step."),
    ("References", "[1] A. Marsh and P. Dell. Shallow water solvers for cities. Journal of Urban Water, 2009.\n"
     "[2] R. Okafor. Learning street depth from past storms. Flood Science, 2017.\n"
     "[3] L. Brandt et al. Sensor-rich flood models at scale. Water Systems, 2019.\n"
     "[4] M. Ito. River graphs for discharge forecasting. Hydrology Letters, 2021."),
]


def with_changes(content: list, changes: dict, without: tuple[str, ...] = ()) -> list:
    """Swap phrases in a paper. Every phrase must exist, so a planted mistake can't silently vanish."""
    text = str(content)
    for old in changes:
        assert old in text, old
    changed = []
    for heading, body in content:
        if heading in without or (isinstance(body, list) and body[0].split(":")[0] in without):
            continue
        if isinstance(body, str):
            for old, new in changes.items():
                body = body.replace(old, new)
        changed.append((heading, body))
    return changed


# The same paper with ten planted mistakes: (check that should find it, words in the finding or its quote).
FLAWED = with_changes(SOUND, {
    "GaugeNet reaches a mean depth error of 6.8 cm, against": "GaugeNet reaches a mean depth error of 6.1 cm, against",
    "Graph networks have been applied to rivers [4], but": "Graph networks have been applied to rivers [9], but",
    "We chose all settings on the validation storms and never used the test storms for tuning.":
        "We tried forty settings and kept the one with the lowest error on the 2022 test storms.",
    "We trained every model five times with different random seeds and report the mean. The standard deviation was "
    "below 0.2 cm for every model.": "We trained every model once.",
    "Testing it in other climates is the next step.": "GaugeNet will always outperform physical models and works in "
        "every city in the world.",
    "Elevation and pipe width are edge features.": "Elevation, pipe width and the TWI are edge features.",
    "We focus on the first hour": "The network is trained for 40 epochs. Table 5 lists all cities. We focus on the first hour",
}, without=("5.1 Ablation Study", "Table 2", "6 Limitations"))
PLANTED = [
    ("numbers", "6.1", "wrong number against Table 1"),
    ("references", "[9]", "citation without a reference"),
    ("references", "[4]", "reference never cited"),
    ("methodology", "test storms", "tuned on the test storms"),
    ("methodology", "ablation", "no ablation study"),
    ("methodology", "once|seed|repeat", "single training run"),
    ("claims", "always|every city", "claim far beyond the evidence"),
    ("clarity", "TWI", "undefined abbreviation"),
    ("sections", "limitations", "no limitations"),
    ("numbers", "Table 5", "table that doesn't exist"),
]


def _wrap(text: str, font: pymupdf.Font, size: float, width: float) -> list[str]:
    """Break text into lines, splitting long words with a hyphen as LaTeX does."""
    lines, current = [], ""
    for word in text.split(" "):
        trial = f"{current} {word}".strip()
        if font.text_length(trial, size) <= width:
            current = trial
            continue
        if len(word) >= 9 and word.isalpha():
            cut = len(word) // 2
            head = f"{current} {word[:cut]}-".strip()
            if font.text_length(head, size) <= width:
                lines.append(head)
                current = word[cut:]
                continue
        lines.append(current)
        current = word
    return [*lines, current]


def build_paper(path: Path, content=CONTENT, title: str = TITLE, repeat_body: int = 1, column_height: float = 300) -> Path:
    """A two-column paper with a running header and page numbers."""
    regular, bold = pymupdf.Font("tiro"), pymupdf.Font("tibo")
    document = pymupdf.open()
    page = None
    column, y = 2, 0.0
    top = 200.0

    def next_column():
        nonlocal page, column, y, top
        column += 1
        if column > 1:
            page = document.new_page(width=612, height=792)
            column = 0
            top = 200.0 if document.page_count == 1 else 90.0
            page.insert_text((54, 40), RUNNING_HEADER, fontname="tiro", fontsize=8)
            page.insert_text((303, 760), str(document.page_count), fontname="tiro", fontsize=9)
            if document.page_count == 1:
                for index, line in enumerate(_wrap(title, bold, 18, 480)):
                    page.insert_text((66, 90 + index * 22), line, fontname="tibo", fontsize=18)
                page.insert_text((230, 150), "R. Example and S. Sample", fontname="tiro", fontsize=11)
        y = top

    def write(line: str, font: str, size: float):
        nonlocal y
        if page is None or y > top + column_height:
            next_column()
        page.insert_text((54 + column * 258, y), line, fontname=font, fontsize=size)
        y += size * 1.25

    def write_table(rows: list):
        """A caption above borderless rows, as most papers print them."""
        nonlocal y
        if y > top + column_height - 14 * len(rows):
            next_column()
        y += 6
        for index, row in enumerate(rows):
            cells = [row] if isinstance(row, str) else row
            for place, cell in enumerate(cells):
                left = 54 + column * 258 + (0 if place == 0 else 90 + (place - 1) * 50)
                page.insert_text((left, y), cell, fontname="tiro", fontsize=9)
            y += 16 if index == 0 else 12
        y += 10

    for heading, text in content:
        if isinstance(text, list):
            write_table(text)
            continue
        if heading:
            y += 8
            write(heading, "tibo", 12)
            y += 3
        copies = 1 if heading == "References" else repeat_body
        for paragraph in text.split("\n") * copies:
            for line in _wrap(paragraph, regular, 10, 240):
                write(line, "tiro", 10)
    document.set_metadata({"title": ""})
    document.save(path)
    document.close()
    return path


def build_scan(path: Path, pages: int = 3) -> Path:
    """Pages that hold only a picture, like a scanned paper."""
    source = pymupdf.open()
    source.new_page().insert_text((72, 90), "This text exists only as pixels.")
    picture = source[0].get_pixmap(dpi=60)
    document = pymupdf.open()
    for _ in range(pages):
        page = document.new_page()
        page.insert_image(page.rect, pixmap=picture)
    document.save(path)
    return path


def build_blank_pages(path: Path, pages: int, password: str | None = None) -> Path:
    document = pymupdf.open()
    for number in range(pages):
        document.new_page().insert_textbox(
            (72, 72, 540, 700), f"Page {number + 1}. " + "Readable words fill this page of the test paper. " * 6
        )
    options = {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": password, "owner_pw": password} if password else {}
    document.save(path, **options)
    return path
