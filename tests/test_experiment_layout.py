import ast
import importlib.util
import json
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/dataset'))
import path_support
import validate_experiments
class ExperimentLayoutTest(unittest.TestCase):
    def test_index_dependencies_reports_and_aliases_resolve(self):
        result = validate_experiments.validate()
        self.assertGreaterEqual(result['index_rows'], len(validate_experiments.REQUIRED_EXISTING_IDS))
    def test_existing_ids_allow_additions_but_not_replacements(self):
        original = set(validate_experiments.REQUIRED_EXISTING_IDS)
        validate_experiments.validate_existing_ids(original | {'a_new_experiment'})
        original.remove('all_methods_20261013')
        with self.assertRaisesRegex(ValueError, 'all_methods_20261013'):
            validate_experiments.validate_existing_ids(original | {'a_new_experiment'})
    def test_nested_windows_receipt_rebases_without_changing_original(self):
        old = ROOT.as_posix() + '/experiments/hs_v_ablation/summary.json'
        receipt = {'source': old.replace('/', chr(92)), 'observations': ['unchanged']}
        mapped = path_support.rebase(receipt)
        self.assertNotEqual(mapped['source'], receipt['source'])
        self.assertTrue(Path(mapped['source']).is_file())
        self.assertEqual(mapped['observations'], receipt['observations'])
    def test_pre_first_migration_script_alias_reaches_current_code(self):
        target = Path(path_support.resolve_path('scripts/compare_hs_v.py'))
        self.assertTrue(target.is_file())
        self.assertIn('archive', target.parts)
    def test_temporal_structure_resolves_real_python_imports(self):
        source = ROOT / 'experiments/boundary_detection/temporal_structure/run_experiment.py'
        tree = ast.parse(source.read_text(encoding='utf8'))
        statements = []
        for statement in tree.body:
            if isinstance(statement, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {'OUT', 'ROOT'} for t in statement.targets): statements.append(statement)
            if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call) and ast.unparse(statement.value.func) == 'sys.path.insert': statements.append(statement)
        original = sys.path[:]
        try:
            context = {'Path': Path, 'sys': sys, '__file__': str(source)}
            exec(compile(ast.Module(body=statements, type_ignores=[]), str(source), 'exec'), context)
            self.assertEqual(context['ROOT'], ROOT)
            for module in ('compare_hs_v', 'compare_pan_full'):
                spec = importlib.util.find_spec(module)
                self.assertIsNotNone(spec)
                self.assertTrue(Path(spec.origin).is_file())
        finally: sys.path[:] = original
if __name__ == '__main__': unittest.main()
