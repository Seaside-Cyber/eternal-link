"""Safe inline chat styles. The hub transports the original ASCII text."""
import re

COLORS = {
    b"bold": 1, b"underline": 4, b"red": 91, b"green": 92, b"yellow": 93, b"blue": 94,
    b"magenta": 95, b"cyan": 96, b"white": 97, b"reset": 0,
}
SYMBOLS = {
    b"heart": ("♥", b"<3"), b"smile": ("☺", b":)"),
    b"star": ("★", b"*"), b"music": ("♪", b"~"),
    b"check": ("✓", b"\xfb"), b"block": ("█", b"\xdb"),
    b"shade": ("▒", b"\xb1"), b"spark": ("∙", b"\xf9"),
}
MARKUP = re.compile(rb"\{\{|\{\b([a-z]+)\}|:([a-z]+):", re.I)
RESET = b"\x1b[0m"
HELP = (
    b"Color: {cyan}Hello{reset}  |  red green yellow blue magenta cyan white",
    b"Symbols: :heart: :smile: :star: :music: :check: :block: :shade: :spark:",
    b"Use {{ for a literal {  |  /style utf8 or /style cp437",
)


def style(text, ansi, encoding):
    def replace(match):
        color, symbol = match.groups()
        if color:
            code = COLORS.get(color.lower())
            if code is not None:
                return f"\x1b[{code}m".encode("ascii") if ansi else b""
        elif symbol:
            pair = SYMBOLS.get(symbol.lower())
            if pair:
                if not ansi:
                    return match[0]
                return pair[0].encode("utf-8") if encoding == "utf8" else pair[1]
        else:
            return b"{"
        return match[0]

    return MARKUP.sub(replace, text)

