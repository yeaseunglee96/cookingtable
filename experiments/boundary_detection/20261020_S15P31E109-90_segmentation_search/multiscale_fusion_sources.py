"""Resolve local import closure for immutable fusion execution guards."""
import ast
from search import HERE


def source_names(*seeds):
    pending=list(seeds);names=set()
    while pending:
        name=pending.pop()
        if name in names:continue
        assert (HERE/name).is_file();names.add(name)
        if not name.endswith('.py'):continue
        for node in ast.walk(ast.parse((HERE/name).read_text(encoding='utf-8-sig'))):
            modules=[node.module] if isinstance(node,ast.ImportFrom) else [a.name for a in node.names] if isinstance(node,ast.Import) else []
            for module in modules:
                if module and (HERE/(module.split('.')[0]+'.py')).is_file():pending.append(module.split('.')[0]+'.py')
    names.add('../20261019_label_frequency_benchmark/run.py')
    return sorted(names)
