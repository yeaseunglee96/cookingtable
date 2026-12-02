"""Integration checks in a uniquely named disposable DB, never the user's DB."""
import copy
import json
from pathlib import Path
import tempfile
import time
from test_collect import collect, document

database = 'robotable_team_labeling_test_' + str(time.time_ns())
if not database.startswith('robotable_team_labeling_test_'):
    raise RuntimeError('Refusing unexpected test database')
created = False
try:
    collect.sql(f'CREATE DATABASE "{database}" OWNER robotable;', 'postgres'); created = True
    with tempfile.TemporaryDirectory(prefix='team-label-tests-') as tmp:
        first = Path(tmp) / 'first.json'; second = Path(tmp) / 'second.json'; bad = Path(tmp) / 'bad.json'
        data = document(); first.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
        result = collect.collect([first], database)
        assert result['inserted'] == 1
        assert collect.collect([first], database)['duplicates'] == 1
        data['videos'][0]['annotation']['author'] = 'another-test-author'
        second.write_text(json.dumps(data), encoding='utf8')
        assert collect.collect([second], database)['inserted'] == 1
        assert collect.sql('SELECT count(*) FROM team_labeling.submission;', database) == '2'
        assert collect.sql('SELECT count(*) FROM team_labeling.latest_submission;', database) == '2'
        data['videos'][0]['annotation']['segments'][0]['label'] = 'revision-two'
        second.write_text(json.dumps(data), encoding='utf8')
        assert collect.collect([second], database)['inserted'] == 1
        assert collect.sql("SELECT segments->0->>'label' FROM team_labeling.latest_submission WHERE author='another-test-author';", database) == 'revision-two'
        invalid = copy.deepcopy(data); invalid['videos'][0]['sha256'] = '0' * 64
        bad.write_text(json.dumps(invalid), encoding='utf8')
        data['videos'][0]['annotation']['segments'][0]['label'] = 'must-not-save'
        second.write_text(json.dumps(data), encoding='utf8')
        try:
            collect.collect([second, bad], database)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid batch was accepted')
        assert collect.sql('SELECT count(*) FROM team_labeling.submission;', database) == '3'
        assert collect.sql("SELECT count(*) FROM information_schema.tables WHERE table_schema='manual_labeling';", database) == '0'
        print('PASS: matching LFS original, PostgreSQL insert, duplicate skip, separate authors, revision history, latest view, whole-batch rejection, manual schema untouched')
finally:
    if created:
        collect.sql(f'DROP DATABASE "{database}";', 'postgres')
