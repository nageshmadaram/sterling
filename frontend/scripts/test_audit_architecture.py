import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('architecture_inventory',Path(__file__).with_name('audit-architecture.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class ArchitectureInventoryTest(unittest.TestCase):
    def test_multi_method_routes_and_dependencies_without_execution(self):
        result=module.inspect_python('fixture.py','''from imaginary import missing
raise RuntimeError("This must never execute")
@router.api_route('/document', methods=['GET', 'HEAD'])
def document(user=Depends(require_admin)): pass
''')
        self.assertEqual([r['method'] for r in result['route_declarations']],['GET','HEAD'])
        self.assertEqual(result['route_declarations'][0]['local_dependencies'],['Depends(require_admin)'])
    def test_dynamic_methods_are_not_invented_as_get(self):
        result=module.inspect_python('fixture.py',"@router.api_route(path='/dynamic', methods=METHODS)\ndef endpoint(): pass")
        self.assertEqual(result['route_declarations'][0]['path'],'/dynamic')
        self.assertEqual(result['route_declarations'][0]['method'],'<unresolved>')
    def test_malformed_python_is_an_error(self):
        with self.assertRaises(SyntaxError):module.inspect_python('bad.py','def broken(')
if __name__=='__main__':unittest.main()
