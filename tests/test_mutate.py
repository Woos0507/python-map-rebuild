from experiments.mutate import apply, mutants_for_line

SRC = 'def f(a, b):\n    if a == b and not a:  # == in a comment\n        return a + 1\n    return "x == y"\n'


def test_operators_swapped_but_not_inside_strings_or_comments():
    ms = mutants_for_line("m.py", SRC, 2)
    assert {(m.old, m.new) for m in ms} == {("==", "!="), ("and", "or"), ("not", "")}
    assert mutants_for_line("m.py", SRC, 4) == []  # only a string on that line


def test_binary_plus_and_number():
    ms = mutants_for_line("m.py", SRC, 3)
    assert {(m.old, m.new) for m in ms} == {("+", "-"), ("1", "2")}


def test_apply_changes_exactly_one_line():
    m = next(m for m in mutants_for_line("m.py", SRC, 2) if m.old == "not")
    out = apply(SRC, m)
    assert out.splitlines()[1] == "    if a == b and a:  # == in a comment"
    assert out.splitlines()[0] == SRC.splitlines()[0] and out.splitlines()[2:] == SRC.splitlines()[2:]
