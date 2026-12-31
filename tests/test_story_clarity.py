"""Check the story data embedded in the standalone game, without a browser."""

import json
import re
from pathlib import Path


def volumes():
    with (Path(__file__).resolve().parents[1] / 'index.html').open() as game:
        for line in game:
            if line.startswith('const volumes={'):
                break
        source = ''
        for line in game:
            if line.startswith('};'):
                break
            source += line
    decoder = json.JSONDecoder()
    books = {}
    for match in re.finditer(r'^  (\w+):|^    (?=\{"where":)', source, re.MULTILINE):
        if match[1]:
            scenes = books[match[1]] = []
        else:
            scene, _ = decoder.raw_decode(source, match.end())
            scenes.append(scene)
    return books


def test_chapter_context():
    books = volumes()
    assert set(books) == {'tide', 'snowline', 'beacons', 'oakyears', 'wellrights', 'reedcall'}
    for name, scenes in books.items():
        size = 40 if name == 'tide' else 20
        assert len(scenes) == size
        assert len({s['brief'] for s in scenes}) == len({s['lead'] for s in scenes}) == size
        for number, scene in enumerate(scenes, 1):
            for text in [scene['brief'], *scene['text'], *(o['reply'] for o in scene['options'])]:
                for n in re.findall(r'\[(\d+)\?', text):
                    assert 0 < int(n) < number, (name, number, text)
        assert len({o['stakes'] for o in scenes[-1]['options']}) == 3


def test_rescue_evidence():
    # Test the story facts independently of button order and clue feedback.
    expected = {
        1: 'Everyone aboard', 2: 'Pulling the boat over solid ground',
        4: 'exposed the seabed', 5: 'Raise both leaves together',
        6: 'two steam winches', 8: 'run into the horses',
        9: 'A household has claimed it', 11: 'paying load on his return trip',
        12: 'missing pin disconnected the brake', 13: 'low tide in the white sector',
        14: 'first sharp note', 16: 'cross the sharp salt',
        19: 'Six days here took twenty-seven years ashore', 20: 'Passengers from the old fleet',
        21: 'water beneath the keel', 23: 'sound one on the left',
        25: 'sleeping passengers on the wagons', 27: 'inside of the most worn bend',
        28: 'chalk marks still match', 29: 'water you can’t burn',
        31: 'last shore party signals from high ground', 32: 'shallow draft',
        34: 'before the hull floats', 35: 'right, faster side',
        36: 'bridle winding tighter', 37: 'loose rope can wind round the propeller',
        38: 'light line can pull a heavier one',
    }
    scenes = volumes()['tide']
    assert len(expected) == sum('inspect' in s or 'test' in s for s in scenes)
    for n, fact in expected.items():
        scene = scenes[n - 1]
        clue = scene.get('inspect') or scene['test']
        assert fact in clue['answers'][clue['correct']], (n, clue['question'])


if __name__ == '__main__':
    test_chapter_context()
    test_rescue_evidence()
