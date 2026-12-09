import json
from collections.abc import Callable
from importlib.util import module_from_spec, spec_from_file_location


def load_request() -> dict:

    with open("/home/user/files/request.json", "r", encoding="utf-8") as file:
        input_data = json.load(file)

        if not isinstance(input_data, dict):
            raise TypeError("Expected a JSON object")

        return input_data


def load_tool() -> Callable:
    # Creamos la especificación del fichero
    spec = spec_from_file_location("tool", "/home/user/files/tool.py")

    if spec is None or spec.loader is None:
        raise ImportError("No se pudo cargar la tool\n")

    # Crea un objeto módulo en memoria
    module = module_from_spec(spec)

    # Ejecuta el código dentro del módulo cargando variables y funciones
    spec.loader.exec_module(module)

    # Extraemos la función 'run'
    runner = getattr(module, "run", None)

    if not callable(runner):
        raise TypeError("No existe un método 'run' o no es ejecutable\n")

    return runner


def execute_tool(function: Callable, input_data: dict) -> dict:
    return function(input_data)


def write_result(result: dict) -> None:
    serialized = json.dumps(result, ensure_ascii=False)
    with open("/home/user/files/result.json", "w", encoding="utf-8") as file:
        file.write(serialized)


def main() -> None:

    try:
        request_input_data = load_request()
        function = load_tool()
        output = execute_tool(function, request_input_data)
        if not isinstance(output, dict):
            write_result(
                {
                    "status": "INVALID_OUTPUT",
                    "output": None,
                    "error_type": "NonObjectOutput",
                }
            )
            return
        try:
            json.dumps(output)
        except (TypeError, ValueError):
            write_result(
                {
                    "status": "INVALID_OUTPUT",
                    "output": None,
                    "error_type": "NonJsonOutput",
                }
            )
            return
        write_result({"status": "SUCCESS", "output": output, "error_type": None})
    except Exception as exc:  # noqa: BLE001 - tool code is untrusted
        write_result(
            {
                "status": "RUNTIME_ERROR",
                "output": None,
                "error_type": type(exc).__name__,
            }
        )


if __name__ == "__main__":
    main()
