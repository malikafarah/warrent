from warrant.contract import Event, Session
from warrant.features import behaviour, without_text


def typed(text, target="newpayee"):
    out, t = [], 0
    for ch in text:
        out += [Event(ts=t, type="keystroke", target=target, key=ch, phase="down"),
                Event(ts=t + 70, type="keystroke", target=target, key=ch, phase="up")]
        t += 130
    return Session(session_id="s", user_id="U0001", events=out)


def test_typed_text_is_removed_but_features_are_unchanged():
    raw = typed("the other heron")
    clean = without_text(raw)
    assert {e.key for e in clean.events} == {"char"}
    assert any(e.common_pair for e in clean.events)
    assert behaviour(clean) == behaviour(raw)
    assert without_text(clean) == clean
