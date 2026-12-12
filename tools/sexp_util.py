"""Reading KiCad S-expressions with sexpdata."""

import sexpdata


def sym_str(node) -> str:
    """The text of an atom, whether parsed as a symbol or a string."""
    if isinstance(node, sexpdata.Symbol):
        return node.value()
    return str(node)


class _RawParser(sexpdata.Parser):
    """Keeps every bare atom as written: `0.10` stays "0.10", not 0.1, and `t` or
    `nil` stay symbols, so values compare exactly."""

    def atom(self, token):
        return sexpdata.Symbol(token)


def loads(text: str):
    """Parse one S-expression, leaving bare atoms as symbols."""
    return _RawParser(text, nil=None, true=None, false=None).parse()[0]
