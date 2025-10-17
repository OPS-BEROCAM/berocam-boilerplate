import pydantic, pydantic_core
print("pydantic =", pydantic.__version__)
print("pydantic_core =", pydantic_core.__version__)

import inspect, pydantic
print("ValidationError module:", pydantic.ValidationError.__module__)
print("Signature:", inspect.signature(pydantic.ValidationError.from_exception_data))

