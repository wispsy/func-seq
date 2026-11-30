"""Run with: function-sequence run examples.greeting:script --checkpoint greeting.progress.json"""

from function_sequence import Script


def collect():
    return {"message": "Hello from function_sequence!"}


def display(message):
    print(message)
    return {"displayed": True}


script = Script("greeting", version="1")
collected = script.add_function(collect)
script.add_function(display, collected["message"])
