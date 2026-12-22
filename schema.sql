CREATE TABLE tickets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event int NOT NULL,
    seat text NOT NULL,
    buyer text NOT NULL
);

ALTER TABLE tickets
    ADD CONSTRAINT one_seat UNIQUE (event, seat);