import csv
import gzip
import io
from collections.abc import Callable

from tables.nflverse.models import NflverseRow


def read_rows[R: NflverseRow](
    data: bytes, model: type[R], keep: Callable[[dict[str, str]], bool] | None = None
) -> list[R]:
    """Parses only `model`'s columns."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    reader = csv.reader(io.StringIO(data.decode("utf-8")))
    header = next(reader)
    wanted = [(i, name) for i, name in enumerate(header) if name in model.model_fields]
    rows = []
    for record in reader:
        values = {name: record[i] for i, name in wanted}
        if keep is None or keep(values):
            rows.append(model.model_validate(values))
    return rows
