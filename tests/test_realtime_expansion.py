from datetime import datetime
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / 'backend'))
import pytest
from assistant.realtime.query import understand

@pytest.mark.parametrize('text', ['Hyderabad humidity', 'IPL points table', 'currency rate today', 'latest developments', 'Python latest version', 'What is the rating of Pushpa?', 'Is Kalki worth watching?', 'ఈరోజు హైదరాబాద్ వాతావరణం ఎలా ఉంది?', 'आज हैदराबाद का मौसम कैसा है?', 'Pushpa movie ka review kaisa hai?', 'Aaj gold rate kitna hai?', 'Can you tell me the weather in Hyderabad?', 'Will it rain in Hyderabad today?'])
def test_expanded_search(text):
    assert understand(text, datetime(2026,12,25)).requires_realtime

@pytest.mark.parametrize('text', ['How does weather work?', 'Explain cricket rules.', 'What is a movie rating?', 'Tell me a joke.', 'Explain how stock markets work.', 'Can you explain why riding in the rain is dangerous?', 'Why is riding in the rain dangerous?'])
def test_normal(text):
    assert not understand(text, datetime(2026,12,25)).requires_realtime
