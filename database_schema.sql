-- Complete PostgreSQL Schema voor WeekPlanner met alle nieuwe functionaliteiten
-- Datum: 2025-10-07

-- Drop existing tables if they exist (voor clean install)
DROP TABLE IF EXISTS feedback CASCADE;
DROP TABLE IF EXISTS recept_categorien CASCADE;
DROP TABLE IF EXISTS categorien CASCADE;
DROP TABLE IF EXISTS favorieten CASCADE;
DROP TABLE IF EXISTS recept_ingredienten CASCADE;
DROP TABLE IF EXISTS ingredienten CASCADE;
DROP TABLE IF EXISTS afbeeldingen CASCADE;
DROP TABLE IF EXISTS user_learning_data CASCADE;
DROP TABLE IF EXISTS global_learning_data CASCADE;
DROP TABLE IF EXISTS recepten CASCADE;
DROP TABLE IF EXISTS gebruikers CASCADE;

-- Gebruikers tabel voor authenticatie
CREATE TABLE gebruikers (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    wachtwoord_hash VARCHAR(255) NOT NULL,
    voornaam VARCHAR(100),
    achternaam VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP,
    is_active BOOLEAN DEFAULT true,
    privacy_settings JSONB DEFAULT '{"data_collection": true, "personalized_suggestions": true, "community_learning": true}'::jsonb
);

-- Recepten tabel (uitgebreid)
CREATE TABLE recepten (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    ingredients TEXT,
    instructions TEXT,
    created_by INTEGER REFERENCES gebruikers(id) ON DELETE SET NULL,
    is_public BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    difficulty_level INTEGER CHECK (difficulty_level BETWEEN 1 AND 5),
    prep_time INTEGER, -- in minutes
    cook_time INTEGER, -- in minutes
    servings INTEGER DEFAULT 4,
    calories_per_serving INTEGER,
    cuisine_type VARCHAR(100),
    season VARCHAR(20) CHECK (season IN ('spring', 'summer', 'autumn', 'winter', 'all')),
    meal_type VARCHAR(50) CHECK (meal_type IN ('breakfast', 'lunch', 'dinner', 'snack', 'dessert')),
    is_approved BOOLEAN DEFAULT false, -- voor content moderatie
    original_source VARCHAR(500), -- URL van originele bron
    popularity_score DECIMAL(3,2) DEFAULT 0.0 -- berekend op basis van feedback
);

-- Ingrediënten tabel
CREATE TABLE ingredienten (
    id SERIAL PRIMARY KEY,
    naam VARCHAR(200) UNIQUE NOT NULL,
    category VARCHAR(100), -- bijv. 'groenten', 'vlees', 'kruiden'
    unit VARCHAR(50), -- standaard eenheid
    calories_per_100g INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Junction table voor recept-ingrediënten relatie
CREATE TABLE recept_ingredienten (
    id SERIAL PRIMARY KEY,
    recept_id INTEGER REFERENCES recepten(id) ON DELETE CASCADE,
    ingredient_id INTEGER REFERENCES ingredienten(id) ON DELETE CASCADE,
    hoeveelheid DECIMAL(10,2),
    eenheid VARCHAR(50),
    is_optional BOOLEAN DEFAULT false,
    UNIQUE(recept_id, ingredient_id)
);

-- Afbeeldingen tabel
CREATE TABLE afbeeldingen (
    id SERIAL PRIMARY KEY,
    recept_id INTEGER REFERENCES recepten(id) ON DELETE CASCADE,
    url VARCHAR(1000) NOT NULL,
    bron VARCHAR(200), -- bijv. 'leukerecepten.nl'
    alt_text VARCHAR(500),
    is_primary BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_broken BOOLEAN DEFAULT false -- voor tracking van broken links
);

-- Gebruiker-gedefinieerde categorieën
CREATE TABLE categorien (
    id SERIAL PRIMARY KEY,
    naam VARCHAR(200) NOT NULL,
    beschrijving TEXT,
    created_by INTEGER REFERENCES gebruikers(id) ON DELETE CASCADE,
    is_system_category BOOLEAN DEFAULT false, -- voor standaard categorieën
    color VARCHAR(7), -- hex color code
    icon VARCHAR(50), -- emoji of icon naam
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(naam, created_by)
);

-- Junction table voor recept-categorieën
CREATE TABLE recept_categorien (
    id SERIAL PRIMARY KEY,
    recept_id INTEGER REFERENCES recepten(id) ON DELETE CASCADE,
    categorie_id INTEGER REFERENCES categorien(id) ON DELETE CASCADE,
    added_by INTEGER REFERENCES gebruikers(id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(recept_id, categorie_id)
);

-- Favorieten tabel
CREATE TABLE favorieten (
    id SERIAL PRIMARY KEY,
    gebruiker_id INTEGER REFERENCES gebruikers(id) ON DELETE CASCADE,
    recept_id INTEGER REFERENCES recepten(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    notities TEXT, -- persoonlijke notities van gebruiker
    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
    UNIQUE(gebruiker_id, recept_id)
);

-- Feedback tabel voor AI learning
CREATE TABLE feedback (
    id SERIAL PRIMARY KEY,
    gebruiker_id INTEGER REFERENCES gebruikers(id) ON DELETE CASCADE,
    recept_id INTEGER REFERENCES recepten(id) ON DELETE CASCADE,
    suggestie_type VARCHAR(100) NOT NULL, -- bijv. 'seasonal', 'similar', 'popular'
    waarde INTEGER CHECK (waarde IN (-1, 1)), -- -1 voor dislike, 1 voor like
    context JSONB, -- extra context over de suggestie
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    session_id VARCHAR(100) -- voor tracking van suggestie sessies
);

-- Gebruiker learning data (individueel)
CREATE TABLE user_learning_data (
    id SERIAL PRIMARY KEY,
    gebruiker_id INTEGER REFERENCES gebruikers(id) ON DELETE CASCADE,
    data_type VARCHAR(100) NOT NULL, -- bijv. 'portion_preference', 'cuisine_preference'
    data_key VARCHAR(200) NOT NULL, -- bijv. ingredient naam, cuisine type
    data_value JSONB NOT NULL, -- flexible JSON data
    confidence_score DECIMAL(3,2) DEFAULT 1.0,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(gebruiker_id, data_type, data_key)
);

-- Global learning data (collectief)
CREATE TABLE global_learning_data (
    id SERIAL PRIMARY KEY,
    data_type VARCHAR(100) NOT NULL,
    data_key VARCHAR(200) NOT NULL,
    data_value JSONB NOT NULL,
    sample_size INTEGER DEFAULT 1,
    confidence_score DECIMAL(3,2) DEFAULT 1.0,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(data_type, data_key)
);

-- Indexes voor performance
CREATE INDEX idx_recepten_created_by ON recepten(created_by);
CREATE INDEX idx_recepten_season ON recepten(season);
CREATE INDEX idx_recepten_meal_type ON recepten(meal_type);
CREATE INDEX idx_recepten_popularity ON recepten(popularity_score DESC);
CREATE INDEX idx_recept_ingredienten_recept ON recept_ingredienten(recept_id);
CREATE INDEX idx_recept_ingredienten_ingredient ON recept_ingredienten(ingredient_id);
CREATE INDEX idx_favorieten_gebruiker ON favorieten(gebruiker_id);
CREATE INDEX idx_feedback_gebruiker ON feedback(gebruiker_id);
CREATE INDEX idx_feedback_recept ON feedback(recept_id);
CREATE INDEX idx_feedback_created_at ON feedback(created_at);
CREATE INDEX idx_user_learning_data_user ON user_learning_data(gebruiker_id);
CREATE INDEX idx_user_learning_data_type ON user_learning_data(data_type);
CREATE INDEX idx_global_learning_data_type ON global_learning_data(data_type);

-- Standaard categorieën invoegen
INSERT INTO categorien (naam, beschrijving, is_system_category, color, icon) VALUES
('Herfstfavorieten', 'Warme, troostende gerechten voor de herfst', true, '#FF6B35', '🍂'),
('Kindvriendelijk', 'Gerechten die kinderen lekker vinden', true, '#FFD93D', '👶'),
('Mealprep', 'Gerechten die goed voorbereid kunnen worden', true, '#6BCF7F', '📦'),
('Snel & Makkelijk', 'Gerechten onder 30 minuten', true, '#4ECDC4', '⚡'),
('Vegetarisch', 'Vegetarische gerechten', true, '#45B7D1', '🥬'),
('Comfort Food', 'Troostende, huiselijke gerechten', true, '#96CEB4', '🏠'),
('Gezond & Licht', 'Gezonde, lichte maaltijden', true, '#FFEAA7', '💚'),
('Feestelijk', 'Gerechten voor speciale gelegenheden', true, '#DDA0DD', '🎉');

-- Standaard ingrediënten categorieën
INSERT INTO ingredienten (naam, category, unit, calories_per_100g) VALUES
('Tomaat', 'groenten', 'stuk', 18),
('Ui', 'groenten', 'stuk', 40),
('Knoflook', 'kruiden', 'teen', 149),
('Olijfolie', 'oliën', 'ml', 884),
('Zout', 'kruiden', 'tl', 0),
('Peper', 'kruiden', 'tl', 251),
('Pasta', 'granen', 'gram', 371),
('Rijst', 'granen', 'gram', 365),
('Kip', 'vlees', 'gram', 239),
('Gehakt', 'vlees', 'gram', 254);

-- Update timestamps functie
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Triggers voor auto-update timestamps
CREATE TRIGGER update_gebruikers_updated_at BEFORE UPDATE ON gebruikers FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_recepten_updated_at BEFORE UPDATE ON recepten FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Views voor handigere queries
CREATE VIEW recepten_with_stats AS
SELECT 
    r.*,
    COUNT(DISTINCT f.id) as favorite_count,
    AVG(CASE WHEN fb.waarde = 1 THEN 1.0 WHEN fb.waarde = -1 THEN 0.0 END) as like_ratio,
    COUNT(DISTINCT fb.id) as feedback_count,
    ARRAY_AGG(DISTINCT c.naam) FILTER (WHERE c.naam IS NOT NULL) as categories
FROM recepten r
LEFT JOIN favorieten f ON r.id = f.recept_id
LEFT JOIN feedback fb ON r.id = fb.recept_id
LEFT JOIN recept_categorien rc ON r.id = rc.recept_id
LEFT JOIN categorien c ON rc.categorie_id = c.id
GROUP BY r.id;

-- View voor user preferences
CREATE VIEW user_preferences AS
SELECT 
    u.id as gebruiker_id,
    u.email,
    json_object_agg(uld.data_type, json_build_object('key', uld.data_key, 'value', uld.data_value, 'confidence', uld.confidence_score)) as preferences
FROM gebruikers u
LEFT JOIN user_learning_data uld ON u.id = uld.gebruiker_id
GROUP BY u.id, u.email;

COMMENT ON TABLE gebruikers IS 'Gebruikers van de WeekPlanner applicatie';
COMMENT ON TABLE recepten IS 'Alle recepten in het systeem, zowel publiek als privé';
COMMENT ON TABLE ingredienten IS 'Genormaliseerde ingrediënten database';
COMMENT ON TABLE feedback IS 'Gebruiker feedback op suggesties voor AI learning';
COMMENT ON TABLE user_learning_data IS 'Individuele gebruiker learning patterns';
COMMENT ON TABLE global_learning_data IS 'Collectieve learning patterns van alle gebruikers';