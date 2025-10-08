#!/usr/bin/env node

/**
 * Migratie script om data van SQLite naar PostgreSQL over te zetten
 * Gebruikt voor WeekPlanner upgrade
 */

const sqlite3 = require('sqlite3').verbose();
const { Pool } = require('pg');
const fs = require('fs');
const path = require('path');

// Database configuraties
const SQLITE_DB_PATH = path.join(__dirname, 'weekmenu.db');
const PG_CONFIG = {
    user: process.env.POSTGRES_USER || 'weekmenu_user',
    host: process.env.POSTGRES_HOST || 'localhost',
    database: process.env.POSTGRES_DB || 'weekmenu',
    password: process.env.POSTGRES_PASSWORD || 'weekmenu_password',
    port: process.env.POSTGRES_PORT || 5432,
};

class DatabaseMigrator {
    constructor() {
        this.pgPool = new Pool(PG_CONFIG);
        this.sqliteDb = null;
        this.migrationLog = [];
    }

    async initialize() {
        console.log('🚀 Starting database migration from SQLite to PostgreSQL...');
        
        // Check if SQLite database exists
        if (!fs.existsSync(SQLITE_DB_PATH)) {
            throw new Error(`SQLite database not found at: ${SQLITE_DB_PATH}`);
        }

        // Initialize SQLite connection
        this.sqliteDb = new sqlite3.Database(SQLITE_DB_PATH, sqlite3.OPEN_READONLY);
        
        // Test PostgreSQL connection
        try {
            const client = await this.pgPool.connect();
            console.log('✅ PostgreSQL connection successful');
            client.release();
        } catch (error) {
            throw new Error(`PostgreSQL connection failed: ${error.message}`);
        }
    }

    async createSchema() {
        console.log('📋 Creating PostgreSQL schema...');
        
        const schemaPath = path.join(__dirname, 'database_schema.sql');
        if (!fs.existsSync(schemaPath)) {
            throw new Error('Schema file not found');
        }

        const schema = fs.readFileSync(schemaPath, 'utf8');
        await this.pgPool.query(schema);
        
        console.log('✅ Schema created successfully');
        this.log('Schema creation', 'success');
    }

    async migrateDishes() {
        console.log('🍽️ Migrating dishes...');
        
        return new Promise((resolve, reject) => {
            this.sqliteDb.all("SELECT * FROM dishes", async (err, rows) => {
                if (err) {
                    reject(err);
                    return;
                }

                let migrated = 0;
                let errors = 0;

                for (const row of rows) {
                    try {
                        // Convert SQLite dish to PostgreSQL format
                        const query = `
                            INSERT INTO recepten (title, ingredients, instructions, is_public, 
                                                difficulty_level, servings, meal_type, season, original_source)
                            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                            RETURNING id
                        `;
                        
                        const values = [
                            row.title || 'Untitled Recipe',
                            row.ingredients || '',
                            row.instructions || row.description || '',
                            true, // is_public
                            this.guessDifficulty(row.ingredients || ''),
                            4, // default servings
                            this.guessMealType(row.title || ''),
                            'all', // default season
                            row.source || null
                        ];

                        const result = await this.pgPool.query(query, values);
                        
                        // Store mapping for later use
                        if (!this.dishMapping) this.dishMapping = new Map();
                        this.dishMapping.set(row.id, result.rows[0].id);
                        
                        migrated++;
                    } catch (error) {
                        console.error(`Error migrating dish ${row.id}:`, error.message);
                        errors++;
                    }
                }

                console.log(`✅ Migrated ${migrated} dishes (${errors} errors)`);
                this.log('Dishes migration', `${migrated} migrated, ${errors} errors`);
                resolve();
            });
        });
    }

    async extractAndMigrateIngredients() {
        console.log('🥕 Extracting and migrating ingredients...');
        
        const dishes = await this.pgPool.query('SELECT id, ingredients FROM recepten WHERE ingredients IS NOT NULL');
        const ingredientMap = new Map();
        let totalIngredients = 0;

        for (const dish of dishes.rows) {
            const ingredients = this.parseIngredients(dish.ingredients);
            
            for (const ingredient of ingredients) {
                const normalized = this.normalizeIngredient(ingredient.name);
                
                if (!ingredientMap.has(normalized)) {
                    try {
                        const query = `
                            INSERT INTO ingredienten (naam, category, unit)
                            VALUES ($1, $2, $3)
                            ON CONFLICT (naam) DO NOTHING
                            RETURNING id
                        `;
                        
                        const result = await this.pgPool.query(query, [
                            normalized,
                            this.guessCategory(normalized),
                            this.guessUnit(normalized)
                        ]);
                        
                        if (result.rows.length > 0) {
                            ingredientMap.set(normalized, result.rows[0].id);
                        } else {
                            // Get existing ingredient ID
                            const existing = await this.pgPool.query(
                                'SELECT id FROM ingredienten WHERE naam = $1', 
                                [normalized]
                            );
                            if (existing.rows.length > 0) {
                                ingredientMap.set(normalized, existing.rows[0].id);
                            }
                        }
                    } catch (error) {
                        console.error(`Error inserting ingredient ${normalized}:`, error.message);
                    }
                }

                // Link ingredient to recipe
                const ingredientId = ingredientMap.get(normalized);
                if (ingredientId) {
                    try {
                        await this.pgPool.query(`
                            INSERT INTO recept_ingredienten (recept_id, ingredient_id, hoeveelheid, eenheid)
                            VALUES ($1, $2, $3, $4)
                            ON CONFLICT (recept_id, ingredient_id) DO NOTHING
                        `, [
                            dish.id,
                            ingredientId,
                            ingredient.amount || null,
                            ingredient.unit || null
                        ]);
                        totalIngredients++;
                    } catch (error) {
                        console.error(`Error linking ingredient to recipe:`, error.message);
                    }
                }
            }
        }

        console.log(`✅ Processed ${ingredientMap.size} unique ingredients, ${totalIngredients} recipe-ingredient links`);
        this.log('Ingredients extraction', `${ingredientMap.size} unique, ${totalIngredients} links`);
    }

    parseIngredients(ingredientsString) {
        if (!ingredientsString) return [];
        
        // Split by newlines, commas, or semicolons
        const lines = ingredientsString.split(/[\n,;]+/);
        const ingredients = [];

        for (let line of lines) {
            line = line.trim();
            if (!line) continue;

            // Try to extract amount, unit, and name
            const match = line.match(/^(\d+(?:[.,]\d+)?)\s*(\w+)?\s*(.+)$/);
            
            if (match) {
                ingredients.push({
                    amount: parseFloat(match[1].replace(',', '.')),
                    unit: match[2] || null,
                    name: match[3].trim()
                });
            } else {
                ingredients.push({
                    amount: null,
                    unit: null,
                    name: line
                });
            }
        }

        return ingredients;
    }

    normalizeIngredient(name) {
        return name.toLowerCase()
                   .replace(/[^\w\s]/g, '')
                   .trim()
                   .substring(0, 200);
    }

    guessCategory(ingredient) {
        const categories = {
            'groenten': ['tomaat', 'ui', 'paprika', 'wortel', 'courgette', 'aubergine', 'broccoli', 'bloemkool'],
            'vlees': ['kip', 'rund', 'varken', 'gehakt', 'spek', 'ham', 'worst'],
            'vis': ['zalm', 'tonijn', 'kabeljauw', 'garnaal', 'mossels'],
            'zuivel': ['melk', 'kaas', 'yoghurt', 'boter', 'room'],
            'granen': ['rijst', 'pasta', 'brood', 'meel', 'havermout'],
            'kruiden': ['zout', 'peper', 'basilicum', 'oregano', 'peterselie', 'knoflook'],
            'oliën': ['olijfolie', 'boter', 'margarine']
        };

        for (const [category, items] of Object.entries(categories)) {
            if (items.some(item => ingredient.includes(item))) {
                return category;
            }
        }
        return 'overig';
    }

    guessUnit(ingredient) {
        if (ingredient.includes('olie') || ingredient.includes('melk')) return 'ml';
        if (ingredient.includes('zout') || ingredient.includes('peper')) return 'tl';
        if (ingredient.includes('ui') || ingredient.includes('tomaat')) return 'stuk';
        return 'gram';
    }

    guessDifficulty(ingredients) {
        const ingredientCount = (ingredients || '').split(/[\n,;]+/).filter(i => i.trim()).length;
        if (ingredientCount <= 5) return 1;
        if (ingredientCount <= 10) return 2;
        if (ingredientCount <= 15) return 3;
        return 4;
    }

    guessMealType(title) {
        const lower = title.toLowerCase();
        if (lower.includes('ontbijt') || lower.includes('breakfast')) return 'breakfast';
        if (lower.includes('lunch') || lower.includes('broodbeleg')) return 'lunch';
        if (lower.includes('dessert') || lower.includes('toetje')) return 'dessert';
        if (lower.includes('snack') || lower.includes('hapje')) return 'snack';
        return 'dinner';
    }

    async createDefaultUser() {
        console.log('👤 Creating default admin user...');
        
        const bcrypt = require('bcrypt');
        const hashedPassword = await bcrypt.hash('admin123', 10);
        
        try {
            const result = await this.pgPool.query(`
                INSERT INTO gebruikers (email, wachtwoord_hash, voornaam, achternaam)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (email) DO NOTHING
                RETURNING id
            `, ['admin@weekmenu.nl', hashedPassword, 'Admin', 'User']);
            
            if (result.rows.length > 0) {
                console.log('✅ Default admin user created');
                this.log('Default user', 'Created admin@weekmenu.nl');
            } else {
                console.log('ℹ️ Default admin user already exists');
            }
        } catch (error) {
            console.error('Error creating default user:', error.message);
        }
    }

    async updateRecipeOwnership() {
        console.log('👥 Updating recipe ownership...');
        
        // Get admin user ID
        const adminResult = await this.pgPool.query(
            'SELECT id FROM gebruikers WHERE email = $1', 
            ['admin@weekmenu.nl']
        );
        
        if (adminResult.rows.length > 0) {
            const adminId = adminResult.rows[0].id;
            
            await this.pgPool.query(
                'UPDATE recepten SET created_by = $1 WHERE created_by IS NULL',
                [adminId]
            );
            
            console.log('✅ Updated recipe ownership');
            this.log('Recipe ownership', 'Updated to admin user');
        }
    }

    log(operation, status) {
        this.migrationLog.push({
            timestamp: new Date().toISOString(),
            operation,
            status
        });
    }

    async generateReport() {
        console.log('\n📊 Migration Report:');
        console.log('==================');
        
        for (const entry of this.migrationLog) {
            console.log(`${entry.timestamp}: ${entry.operation} - ${entry.status}`);
        }

        // Get final counts
        const receptenCount = await this.pgPool.query('SELECT COUNT(*) FROM recepten');
        const ingredientenCount = await this.pgPool.query('SELECT COUNT(*) FROM ingredienten');
        const linksCount = await this.pgPool.query('SELECT COUNT(*) FROM recept_ingredienten');
        const gebruikersCount = await this.pgPool.query('SELECT COUNT(*) FROM gebruikers');

        console.log('\n📈 Final Statistics:');
        console.log(`Recepten: ${receptenCount.rows[0].count}`);
        console.log(`Ingrediënten: ${ingredientenCount.rows[0].count}`);
        console.log(`Recipe-Ingredient links: ${linksCount.rows[0].count}`);
        console.log(`Gebruikers: ${gebruikersCount.rows[0].count}`);

        // Save report to file
        const report = {
            migration_date: new Date().toISOString(),
            log: this.migrationLog,
            final_counts: {
                recepten: parseInt(receptenCount.rows[0].count),
                ingredienten: parseInt(ingredientenCount.rows[0].count),
                recept_ingredienten: parseInt(linksCount.rows[0].count),
                gebruikers: parseInt(gebruikersCount.rows[0].count)
            }
        };

        fs.writeFileSync(
            path.join(__dirname, 'migration_report.json'),
            JSON.stringify(report, null, 2)
        );

        console.log('\n✅ Migration completed successfully!');
        console.log('📄 Detailed report saved to migration_report.json');
    }

    async run() {
        try {
            await this.initialize();
            await this.createSchema();
            await this.migrateDishes();
            await this.extractAndMigrateIngredients();
            await this.createDefaultUser();
            await this.updateRecipeOwnership();
            await this.generateReport();
        } catch (error) {
            console.error('❌ Migration failed:', error.message);
            process.exit(1);
        } finally {
            if (this.sqliteDb) {
                this.sqliteDb.close();
            }
            await this.pgPool.end();
        }
    }
}

// Run migration if called directly
if (require.main === module) {
    const migrator = new DatabaseMigrator();
    migrator.run();
}

module.exports = DatabaseMigrator;