"""Validate local schema resources and representative exported runtime data."""
from pathlib import Path
from tempfile import TemporaryDirectory

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from function_sequence import Input, Operation, Pipeline, Ref, Script, Step, load
from function_sequence.storage import CheckpointStore
from function_sequence.values import decode_json

ROOT=Path(__file__).resolve().parents[1]


def main():
    resources={}
    for path in sorted((ROOT/'specification').glob('*.schema.json')):
        schema=decode_json(path.read_bytes())
        Draft202012Validator.check_schema(schema)
        resources[schema['$id']]=schema
    registry=Registry().with_resources((uri,Resource.from_contents(schema)) for uri,schema in resources.items())
    def validate(kind,version,value):
        schema=resources['urn:wispsy:function-sequence:'+kind+':'+str(version)]
        Draft202012Validator(schema,registry=registry,format_checker=FormatChecker()).validate(value)
    def normalize(text: str) -> str:return text.lower()
    operation=Operation('text.normalize',normalize)
    validate('operation',1,operation.describe())
    pipeline=Pipeline('text',version='1',steps=(Step('clean','text.normalize',{'text':Input('text')}),),outputs={'text':Ref('clean')})
    validate('workflow',2,pipeline.manifest)
    validate('workflow',2,load(ROOT/'examples/text.json').inspect())
    script=Script('native')
    first=script.add_function(normalize,'HELLO')
    script.add_function(normalize,first,step_id='again')
    validate('sequence',1,script.manifest)
    with TemporaryDirectory() as temporary:
        checkpoint=Path(temporary)/'progress.json'
        script.run(checkpoint=checkpoint,pace='function')
        validate('execution',1,CheckpointStore(checkpoint).read())
        script.run(checkpoint=checkpoint)
        validate('execution',1,CheckpointStore(checkpoint).read())
    workflow_validator=Draft202012Validator(resources['urn:wispsy:function-sequence:workflow:2'],registry=registry)
    invalid=pipeline.manifest
    invalid['steps'][0]['import']='unselected:code'
    if workflow_validator.is_valid(invalid):raise AssertionError('Unknown executable fields were accepted')
    expression_validator=Draft202012Validator(resources['urn:wispsy:function-sequence:expression:1'],registry=registry)
    if expression_validator.is_valid({'ref':{'step':'clean','path':[True]}}):raise AssertionError('Boolean reference indexes were accepted')
    print(f'Validated {len(resources)} local schemas, operation/workflow/sequence exports and paused/completed execution records.')


if __name__=='__main__':main()
