..
    SPDX-FileCopyrightText: 2017-2018 CERN.
    SPDX-License-Identifier: MIT

Configuration
=============

The default values of configuration options are guessed based on installed
packages.

.. data:: SQLALCHEMY_DATABASE_URI

   The database URI that should be used for the connection. Defaults to
   ``'sqlite:///<instance_path>/<app.name>.db'``.

.. data:: SQLALCHEMY_ECHO

   Enables debug output containing database queries. Defaults to ``True``
   if application is in debug mode (``app.debug == True``).


.. data:: DB_VERSIONING

   Enables versioning support using SQLAlchemy-Continuum. Defaults to ``True``
   if ``sqlalchemy_continuum`` package is installed.


.. data:: DB_VERSIONING_USER_MODEL

   User class used by versioning manager. Defaults to ``'User'`` if
   ``invenio_accounts`` package is installed.


.. data:: DB_SESSION_BIND_FUNC

   Function (or import string, e.g. ``"mypackage.db:routed_bind"``) used for
   dynamically selecting the SQLAlchemy session bind engine/connection. The function
   accepts the ``db.session`` instance and the original
   ``flask_sqlalchemy.session.Session.get_bind(*args, **kwargs)`` arguments, i.e. it is
   like a method call. Returning ``None`` falls back to the default bind. Defaults to
   ``None``.

   This function is particularly useful for dynamic connection routing, e.g. in the case
   of primary-replica database setups, where some read operations could be routed to a
   read replica database, while write operations would go to the primary as normal.

   The returned bind is used for every statement of the session, including flushes. If
   a write happens while routed to a read replica, PostgreSQL rejects it with
   ``cannot execute ... in a read-only transaction``, so only route operations that
   never write.


.. data:: DB_READ_ONLY_SESSION_SUPPORT

   Enables read-only sessions through
   ``invenio_db.utils.read_only_session()``. On databases other than
   PostgreSQL it also registers session events that record writes, which the
   function checks before it rolls back an open transaction. When disabled,
   ``read_only_session()`` runs its block in the normal transaction, without
   autocommit or checks. Defaults to ``False``.


.. data:: ALEMBIC

   Dictionary containing general configuration for Flask-Alembic. It contains
   defaults for following keys:

   * ``'script_location'`` points to location of the migrations directory.
     It is **required** key and defaults to location of ``invenio_db.alembic``
     package resource.

   * ``'version_locations'`` lists location of all independent named branches
     specified by Invenio packages in ``invenio_db.alembic`` entry point
     group.


Please check following packages for further configuration options:

1. `Flask-SQLAlchemy <https://flask-sqlalchemy.readthedocs.io/en/stable/config/>`_
2. `Flask-Alembic <https://flask-alembic.readthedocs.io/en/latest/config/>`_
3. `SQLAlchemy-Continuum <https://sqlalchemy-continuum.readthedocs.io/en/latest/configuration.html>`_
