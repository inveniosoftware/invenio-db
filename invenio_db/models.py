# SPDX-FileCopyrightText: 2026 Graz University of Technology.
# SPDX-License-Identifier: MIT

"""Models."""

import sqlalchemy as sa


class ColumnDumpMixin:
    """Mixin for SQLAlchemy models to dump column attributes to a dictionary.

    Intended to be used alongside actual SQLAlchemy ``Model`` classes
    (e.g. ``class MyModel(db.Model, ColumnDumpMixin):``).
    """

    def dump(self):
        """Dump the model's mapped column attributes to a dictionary.

        :return: Dictionary mapping each column attribute key to its value.
        """
        return {
            c.key: getattr(self, c.key) for c in sa.inspect(self).mapper.column_attrs
        }
