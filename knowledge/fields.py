from pgvector.django import VectorField as PgVectorField


class EmbeddingField(PgVectorField):
    """pgvector on Postgres; plain text so SQLite tests can still migrate."""

    def db_type(self, connection):
        if connection.vendor != "postgresql":
            return "text"
        return super().db_type(connection)
