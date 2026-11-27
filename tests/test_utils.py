# SPDX-FileCopyrightText: 2017-2018 CERN.
# SPDX-FileCopyrightText: 2023 Graz University of Technology.
# SPDX-License-Identifier: MIT

"""Test DB utilities."""

import pytest
import sqlalchemy as sa
from sqlalchemy_continuum import remove_versioning
from sqlalchemy_utils.types import StringEncryptedType
from utils import requires_postgresql

from invenio_db import InvenioDB
from invenio_db.utils import (
    read_only_session,
    rebuild_encrypted_properties,
    versioning_model_classname,
    versioning_models_registered,
)


def test_rebuild_encrypted_properties(db, app):
    old_secret_key = "SECRET_KEY_1"
    new_secret_key = "SECRET_KEY_2"
    app.secret_key = old_secret_key

    def _secret_key():
        return app.config.get("SECRET_KEY").encode("utf-8")

    class Demo(db.Model):
        __tablename__ = "demo"
        pk = db.Column(sa.Integer, primary_key=True)
        et = db.Column(
            StringEncryptedType(length=255, type_in=db.Unicode, key=_secret_key),
            nullable=False,
        )

    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        d1 = Demo(et="something")
        db.session.add(d1)
        db.session.commit()

    app.secret_key = new_secret_key

    with app.app_context():
        with pytest.raises(ValueError):
            db.session.query(Demo).all()
        with pytest.raises(AttributeError):
            rebuild_encrypted_properties(old_secret_key, Demo, ["nonexistent"], db)
        assert app.secret_key == new_secret_key

    with app.app_context():
        with pytest.raises(ValueError):
            db.session.query(Demo).all()
        rebuild_encrypted_properties(old_secret_key, Demo, ["et"], db)
        d1_after = db.session.query(Demo).first()
        assert d1_after.et == "something"

    with app.app_context():
        db.drop_all()


def test_versioning_model_classname(db, app):
    """Test the versioning model utilities."""

    class FooClass(db.Model):
        __versioned__ = {}
        pk = db.Column(db.Integer, primary_key=True)

    app.config["DB_VERSIONING"] = True
    idb = InvenioDB(app)
    manager = idb.versioning_manager
    manager.options["use_module_name"] = True
    assert versioning_model_classname(manager, FooClass) == "Test_UtilsFooClassVersion"
    manager.options["use_module_name"] = False
    assert versioning_model_classname(manager, FooClass) == "FooClassVersion"
    assert versioning_models_registered(manager, db.Model)
    remove_versioning(manager=manager)


def _backend(db, pid):
    """Return a backend's state and its lock modes on the demo table."""
    with db.engine.connect() as conn:
        state = conn.execute(
            sa.text("SELECT state FROM pg_stat_activity WHERE pid = :pid"),
            {"pid": pid},
        ).scalar()
        locks = conn.execute(
            sa.text(
                "SELECT mode FROM pg_locks "
                "WHERE pid = :pid AND relation = 'read_only_demo'::regclass"
            ),
            {"pid": pid},
        ).scalars()
    return state, set(locks)


def test_read_only_session(db, app):
    """Keep loaded objects in the session and allow writes after the block."""

    class ReadOnlyDemo(db.Model):
        __tablename__ = "read_only_demo"
        pk = db.Column(sa.Integer, primary_key=True)

    app.config["DB_READ_ONLY_SESSION_SUPPORT"] = True
    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        demo = ReadOnlyDemo(pk=1)
        db.session.add(demo)
        db.session.commit()
        try:
            with read_only_session(db) as session:
                assert session.query(ReadOnlyDemo).count() == 1

            assert demo in db.session
            assert demo.pk == 1

            db.session.add(ReadOnlyDemo(pk=2))
            db.session.commit()
            assert db.session.query(ReadOnlyDemo).count() == 2
        finally:
            db.session.rollback()
            db.drop_all()


@requires_postgresql
def test_read_only_session_releases_locks(db, app):
    """Leave the connection idle, without locks, between queries."""

    class ReadOnlyDemo(db.Model):
        __tablename__ = "read_only_demo"
        pk = db.Column(sa.Integer, primary_key=True)

    app.config["DB_READ_ONLY_SESSION_SUPPORT"] = True
    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        try:
            with read_only_session(db) as session:
                pid = session.execute(sa.text("SELECT pg_backend_pid()")).scalar()
                assert session.query(ReadOnlyDemo).count() == 0
                assert _backend(db, pid) == ("idle", set())

            # After the block, writes take locks in a normal transaction again
            pid = db.session.execute(sa.text("SELECT pg_backend_pid()")).scalar()
            db.session.add(ReadOnlyDemo(pk=1))
            db.session.flush()
            assert "RowExclusiveLock" in _backend(db, pid)[1]
        finally:
            db.session.rollback()
            db.drop_all()


def test_read_only_session_open_transaction(db, app):
    """Roll back an open transaction that has only read, refuse one with writes."""

    class ReadOnlyDemo(db.Model):
        __tablename__ = "read_only_demo"
        pk = db.Column(sa.Integer, primary_key=True)

    app.config["DB_READ_ONLY_SESSION_SUPPORT"] = True
    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        try:
            db.session.execute(sa.text("SELECT 1"))
            with read_only_session(db):
                pass

            db.session.add(ReadOnlyDemo(pk=1))
            with pytest.raises(RuntimeError):
                with read_only_session(db):
                    pass

            db.session.flush()
            with pytest.raises(RuntimeError):
                with read_only_session(db):
                    pass
            db.session.rollback()
            assert db.session.query(ReadOnlyDemo).count() == 0

            # An ORM insert counts as a write too
            db.session.execute(sa.insert(ReadOnlyDemo).values(pk=1))
            with pytest.raises(RuntimeError):
                with read_only_session(db):
                    pass
            db.session.rollback()

            # Refuse to run inside a savepoint, even one without writes
            with db.session.begin_nested():
                with pytest.raises(RuntimeError):
                    with read_only_session(db):
                        pass
            db.session.rollback()
        finally:
            db.session.rollback()
            db.drop_all()


@pytest.mark.parametrize(
    "write",
    [
        lambda session, model: session.add(model(pk=2)),
        lambda session, model: session.merge(model(pk=2)),
        lambda session, model: session.delete(session.get(model, 1)),
        lambda session, model: setattr(session.get(model, 1), "pk", 2),
        lambda session, model: session.query(model).update({"pk": 2}),
        lambda session, model: session.execute(sa.insert(model).values(pk=2)),
        lambda session, model: session.execute(sa.delete(model)),
        lambda session, model: (session.commit(), session.add(model(pk=2))),
        lambda session, model: session.query(model).with_for_update().all(),
        lambda session, model: session.query(model).yield_per(10).all(),
        lambda session, model: session.scalars(
            sa.select(model).execution_options(yield_per=10)
        ).all(),
        lambda session, model: session.execute(
            sa.select(model), execution_options={"stream_results": True}
        ).all(),
    ],
    ids=[
        "add",
        "merge",
        "delete",
        "dirty",
        "query-update",
        "insert",
        "bulk-delete",
        "after-commit",
        "for-update",
        "yield-per",
        "yield-per-option",
        "stream-results",
    ],
)
def test_read_only_session_refuses_writes(db, app, write):
    """Refuse writes, row locks and streaming inside the block."""

    class ReadOnlyDemo(db.Model):
        __tablename__ = "read_only_demo"
        pk = db.Column(sa.Integer, primary_key=True)

    app.config["DB_READ_ONLY_SESSION_SUPPORT"] = True
    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        db.session.add(ReadOnlyDemo(pk=1))
        db.session.commit()
        try:
            with read_only_session(db) as session:
                with pytest.raises(RuntimeError):
                    write(session, ReadOnlyDemo)
                    session.flush()

            with db.engine.connect() as conn:
                rows = conn.execute(sa.text("SELECT pk FROM read_only_demo"))
                assert rows.scalars().all() == [1]
        finally:
            db.session.rollback()
            db.drop_all()


def test_read_only_session_disabled(db, app):
    """Run the block in the normal transaction when not enabled."""

    class ReadOnlyDemo(db.Model):
        __tablename__ = "read_only_demo"
        pk = db.Column(sa.Integer, primary_key=True)

    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        try:
            db.session.add(ReadOnlyDemo(pk=1))
            db.session.flush()
            with read_only_session(db) as session:
                session.add(ReadOnlyDemo(pk=2))
                session.flush()

            # Neither write was committed, so the caller's rollback removes both
            db.session.rollback()
            assert db.session.query(ReadOnlyDemo).count() == 0
        finally:
            db.session.rollback()
            db.drop_all()


@requires_postgresql
def test_read_only_session_raw_write(db, app):
    """Refuse to roll back a transaction with raw SQL writes on PostgreSQL."""
    app.config["DB_READ_ONLY_SESSION_SUPPORT"] = True

    class ReadOnlyDemo(db.Model):
        __tablename__ = "read_only_demo"
        pk = db.Column(sa.Integer, primary_key=True)

    InvenioDB(app, entry_point_group=False, db=db)

    with app.app_context():
        db.create_all()
        try:
            db.session.execute(sa.text("INSERT INTO read_only_demo VALUES (1)"))
            with pytest.raises(RuntimeError):
                with read_only_session(db):
                    pass
            assert db.session.query(ReadOnlyDemo).count() == 1
        finally:
            db.session.rollback()
            db.drop_all()
