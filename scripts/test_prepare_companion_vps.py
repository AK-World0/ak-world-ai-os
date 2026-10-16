import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('prepare', Path(__file__).with_name('prepare_companion_vps.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class GuardTests(unittest.TestCase):
    def test_database_identity_excludes_secret_but_not_database_or_port(self):
        first = {'DATABASE_URL': 'postgresql+psycopg://a:private@postgres:5432/business'}
        second = {'DATABASE_URL': 'postgresql+psycopg://b:different@postgres/business'}
        self.assertEqual(m.database_target(first), m.database_target(second))
        self.assertNotEqual(m.database_target(first), m.database_target({'DATABASE_URL': 'postgresql://b:x@postgres/other'}))
        self.assertNotEqual(m.database_target(first), m.database_target({'DATABASE_URL': 'postgresql://b:x@postgres:5433/business'}))

    def test_multiline_env_cannot_inject_second_docker_variable(self):
        with self.assertRaises(ValueError):
            m.environment({'Config': {'Env': ['KEY=value\nDATABASE_URL=wrong']}})
        self.assertEqual(m.environment({'Config': {'Env': ['KEY=value=with=equals']}}), {'KEY': 'value=with=equals'})

    def test_restart_or_replacement_is_not_unchanged(self):
        first = {'Id': 'one', 'Image': 'img', 'State': {'StartedAt': 'first'}}
        restart = {'Id': 'one', 'Image': 'img', 'State': {'StartedAt': 'second'}}
        replacement = {'Id': 'two', 'Image': 'img', 'State': {'StartedAt': 'first'}}
        self.assertFalse(m.unchanged(first, restart))
        self.assertFalse(m.unchanged(first, replacement))

    def test_changed_baseline_stops_before_git_or_mutations(self):
        with patch.object(m.os, 'geteuid', return_value=0), patch.object(m.socket, 'gethostname', return_value='srv1909543'), patch.object(m, 'inspect', return_value={'Image': 'unexpected'}), patch.object(m, 'git') as git:
            with self.assertRaisesRegex(ValueError, 'baseline changed'):
                m.main()
            git.assert_not_called()


if __name__ == '__main__':
    unittest.main()
