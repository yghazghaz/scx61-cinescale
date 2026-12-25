CREATE TABLE visitor_movies (
    visitor TEXT NOT NULL,
    movie INTEGER NOT NULL,
    saved INTEGER NOT NULL DEFAULT 0,
    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (visitor, movie)
);
--> statement-breakpoint
CREATE TABLE profiles (visitor TEXT PRIMARY KEY NOT NULL, mode TEXT NOT NULL);
--> statement-breakpoint
CREATE TABLE hidden_movies (movie INTEGER PRIMARY KEY NOT NULL);
--> statement-breakpoint
CREATE TABLE settings (name TEXT PRIMARY KEY NOT NULL, value INTEGER NOT NULL);
--> statement-breakpoint
CREATE TABLE admin_sessions (token TEXT PRIMARY KEY NOT NULL, expires INTEGER NOT NULL);
