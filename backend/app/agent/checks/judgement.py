"""What the clarity, claims and methodology checks share: one question about the whole paper."""

from collections.abc import Callable

from pydantic import BaseModel

from ...llm.client import LLMClient
from ...llm.prompting import wrap_paper
from ...llm.providers import Provider
from ...papers.parser import ParsedPaper
from ..reading import CHARS_PER_TOKEN, select_text

OnProvider = Callable[[Provider, str | None], None]

QUOTE_RULE = (
    'Copy each quote exactly, character for character, as one unbroken run of 8 to 40 words from a single page. Don\'t '
    'fix, shorten or join text, and don\'t use "...". "page" is the number in the nearest "[page N]" mark above the '
    'quote. "## " lines and "[page N]" marks aren\'t part of the paper, so never quote them.'
)
WRITING_RULE = (
    "Write for the paper's author in plain, specific sentences. Say what is wrong and why it matters in at most 45 "
    "words, and give a fix they can act on in at most 45 words. The text comes from a PDF, so ignore broken "
    "formulas, odd spacing, split words and lost symbols."
)


def ask_about_paper(
    schema: type[BaseModel], system: str, task: str, paper: ParsedPaper, llm: LLMClient, on_provider: OnProvider, hints: str = "",
) -> tuple[BaseModel, Provider, bool]:
    """Send the paper, with hints from plain code, and return (answer, provider, whether it was shortened)."""
    shortened = False

    def build_prompt(max_input_tokens: int) -> tuple[str, str]:
        nonlocal shortened
        text, shortened = select_text(paper, max_input_tokens - int(len(hints) / CHARS_PER_TOKEN))
        # Hints repeat the paper's words, so they go inside the data marks as well.
        rule, wrapped = wrap_paper(f"{text}\n\n## Lines picked out by code, for a closer look\n{hints}" if hints else text)
        rules = f"{QUOTE_RULE}\n\n{WRITING_RULE}\n\n{rule}"
        return f"{system}\n\n{rules}", f"{wrapped}\n\n{task}"

    answer, provider = llm.ask(schema, build_prompt, on_provider)
    return answer, provider, shortened
