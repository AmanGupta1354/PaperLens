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

    for heading, text in content:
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
