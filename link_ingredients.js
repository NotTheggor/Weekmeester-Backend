#!/usr/bin/env node

/**
 * Ingrediënten Koppel Script voor WeekPlanner
 * 
 * Dit script haalt alle recepten op uit PostgreSQL en:
 * 1. Extraheert ingrediënten per recept
 * 2. Slaat unieke ingrediënten op in ingredienten tabel
 * 3. Vult de koppeltabel recept_ingredienten
 * 4. Voorkomt duplicaten
 * 5. Toont uitgebreide logging
 */

const { Pool } = require('pg');
const fs = require('fs');
const path = require('path');

// Database configuratie
const pool = new Pool({
    user: process.env.POSTGRES_USER || 'weekmenu_user',
    host: process.env.POSTGRES_HOST || 'localhost',
    database: process.env.POSTGRES_DB || 'weekmenu',
    password: process.env.POSTGRES_PASSWORD || 'weekmenu_password',
    port: process.env.POSTGRES_PORT || 5432,
});

class IngredientLinker {
    constructor() {
        this.processedRecipes = 0;
        this.addedIngredients = 0;
        this.createdLinks = 0;
        this.errors = 0;
        this.ingredientCache = new Map();
        this.log = [];
    }

    async run() {
        console.log('🔗 Starting ingredient linking process...');
        
        try {
            await this.loadExistingIngredients();
            await this.processRecipes();
            await this.generateReport();
        } catch (error) {
            console.error('❌ Fatal error:', error);
            process.exit(1);
        } finally {
            await pool.end();
        }
    }

    async loadExistingIngredients() {
        console.log('📚 Loading existing ingredients...');
        
        const result = await pool.query('SELECT id, naam FROM ingredienten');
        
        for (const row of result.rows) {
            this.ingredientCache.set(row.naam.toLowerCase(), row.id);
        }
        
        console.log(`✅ Loaded ${result.rows.length} existing ingredients`);
        this.logMessage('ingredient_load', `Loaded ${result.rows.length} existing ingredients`);
    }

    async processRecipes() {
        console.log('🍽️ Processing recipes...');
        
        const result = await pool.query(`
            SELECT id, title, ingredients 
            FROM recepten 
            WHERE ingredients IS NOT NULL 
            AND ingredients != ''
            ORDER BY id
        `);
        
        console.log(`Found ${result.rows.length} recipes with ingredients`);
        
        for (const recipe of result.rows) {
            try {
                await this.processSingleRecipe(recipe);
                this.processedRecipes++;
                
                if (this.processedRecipes % 10 === 0) {
                    console.log(`📊 Processed ${this.processedRecipes}/${result.rows.length} recipes...`);
                }
            } catch (error) {
                console.error(`❌ Error processing recipe ${recipe.id}:`, error.message);
                this.errors++;
            }
        }
    }

    async processSingleRecipe(recipe) {
        const ingredients = this.parseIngredients(recipe.ingredients);
        let linkedCount = 0;

        for (const ingredientData of ingredients) {
            try {
                const ingredientId = await this.ensureIngredientExists(ingredientData);
                
                if (ingredientId) {
                    const linked = await this.linkIngredientToRecipe(recipe.id, ingredientId, ingredientData);
                    if (linked) {
                        linkedCount++;
                        this.createdLinks++;
                    }
                }
            } catch (error) {
                console.error(`Error processing ingredient "${ingredientData.name}" for recipe ${recipe.id}:`, error.message);
            }
        }

        this.logMessage('recipe_processed', 
            `Recipe "${recipe.title}" (ID: ${recipe.id}): ${linkedCount} ingredients linked`
        );
    }

    parseIngredients(ingredientsString) {
        if (!ingredientsString) return [];

        // Split by newlines, semicolons, or numbered lists
        const lines = ingredientsString
            .split(/[\n;]+/)
            .map(line => line.trim())
            .filter(line => line.length > 0);

        const ingredients = [];

        for (let line of lines) {
            // Remove numbers at start (1., 2), etc.)
            line = line.replace(/^\d+[\.\)]\s*/, '');
            
            // Remove bullet points
            line = line.replace(/^[-*•]\s*/, '');
            
            if (line.length < 2) continue;

            const parsed = this.parseIngredientLine(line);
            if (parsed) {
                ingredients.push(parsed);
            }
        }

        return ingredients;
    }

    parseIngredientLine(line) {
        // Patterns to extract amount, unit, and ingredient name
        const patterns = [
            // "250 gram gehakt" or "2 tl zout"
            /^(\d+(?:[.,]\d+)?)\s*(\w+)\s+(.+)$/,
            // "2 uien" or "1 paprika"
            /^(\d+(?:[.,]\d+)?)\s+(.+)$/,
            // "een snufje zout" or "wat peterselie"
            /^(een|wat|enkele|paar)\s+(.+)$/i,
            // Just the ingredient name
            /^(.+)$/
        ];

        for (const pattern of patterns) {
            const match = line.match(pattern);
            if (match) {
                if (pattern.source.includes('\\w+')) {
                    // Pattern with unit
                    return {
                        amount: this.parseAmount(match[1]),
                        unit: this.normalizeUnit(match[2]),
                        name: this.normalizeIngredientName(match[3])
                    };
                } else if (pattern.source.includes('\\d+')) {
                    // Pattern with just amount
                    return {
                        amount: this.parseAmount(match[1]),
                        unit: 'stuk',
                        name: this.normalizeIngredientName(match[2])
                    };
                } else if (pattern.source.includes('een|wat')) {
                    // Pattern with descriptive amount
                    return {
                        amount: null,
                        unit: this.guessUnit(match[2]),
                        name: this.normalizeIngredientName(match[2])
                    };
                } else {
                    // Just ingredient name
                    return {
                        amount: null,
                        unit: this.guessUnit(match[1]),
                        name: this.normalizeIngredientName(match[1])
                    };
                }
            }
        }

        return null;
    }

    parseAmount(amountStr) {
        if (!amountStr) return null;
        
        // Handle fractions like "1/2" or "1 1/2"
        if (amountStr.includes('/')) {
            const parts = amountStr.split(/\s+/);
            let total = 0;
            
            for (const part of parts) {
                if (part.includes('/')) {
                    const [num, den] = part.split('/');
                    total += parseInt(num) / parseInt(den);
                } else {
                    total += parseInt(part);
                }
            }
            return total;
        }
        
        // Handle decimal comma
        const cleaned = amountStr.replace(',', '.');
        const parsed = parseFloat(cleaned);
        
        return isNaN(parsed) ? null : parsed;
    }

    normalizeUnit(unit) {
        if (!unit) return null;

        const unitMappings = {
            'g': 'gram',
            'gr': 'gram',
            'gram': 'gram',
            'kg': 'kilogram',
            'kilo': 'kilogram',
            'ml': 'milliliter',
            'cl': 'centiliter',
            'dl': 'deciliter',
            'l': 'liter',
            'liter': 'liter',
            'tl': 'theelepel',
            'el': 'eetlepel',
            'eetlepel': 'eetlepel',
            'theelepel': 'theelepel',
            'kopje': 'kopje',
            'kopjes': 'kopje',
            'blik': 'blik',
            'blikje': 'blik',
            'pakje': 'pakje',
            'zakje': 'zakje',
            'stuk': 'stuk',
            'stuks': 'stuk'
        };

        return unitMappings[unit.toLowerCase()] || unit.toLowerCase();
    }

    normalizeIngredientName(name) {
        if (!name) return '';
        
        // Remove extra whitespace
        name = name.trim().replace(/\s+/g, ' ');
        
        // Remove common prefixes/suffixes
        name = name.replace(/^(verse|gedroogde|fijngesneden|gehakte|gesneden)\s+/i, '');
        name = name.replace(/\s+(vers|gedroogd|fijngesneden|gehakt|gesneden)$/i, '');
        
        // Handle parentheses content
        name = name.replace(/\s*\([^)]*\)/g, '');
        
        // Normalize common ingredient names
        const nameNormalizations = {
            'ui': 'ui',
            'uien': 'ui',
            'uie': 'ui',
            'tomaat': 'tomaat',
            'tomaten': 'tomaat',
            'paprika': 'paprika',
            "paprika's": 'paprika',
            'knoflook': 'knoflook',
            'knoflookteen': 'knoflook',
            'knoflooktenen': 'knoflook'
        };
        
        const normalized = nameNormalizations[name.toLowerCase()];
        return normalized || name.toLowerCase();
    }

    guessUnit(ingredientName) {
        const name = ingredientName.toLowerCase();
        
        if (name.includes('olie') || name.includes('melk') || name.includes('water')) {
            return 'milliliter';
        }
        if (name.includes('zout') || name.includes('peper') || name.includes('kruiden')) {
            return 'theelepel';
        }
        if (name.includes('ui') || name.includes('paprika') || name.includes('tomaat')) {
            return 'stuk';
        }
        
        return 'gram';
    }

    guessCategory(ingredientName) {
        const name = ingredientName.toLowerCase();
        
        const categories = {
            'groenten': ['ui', 'tomaat', 'paprika', 'wortel', 'courgette', 'aubergine', 'broccoli', 'bloemkool', 'spinazie', 'sla'],
            'vlees': ['kip', 'rund', 'varken', 'gehakt', 'spek', 'ham', 'worst', 'kipfilet', 'biefstuk'],
            'vis': ['zalm', 'tonijn', 'kabeljauw', 'garnaal', 'mossels', 'vis'],
            'zuivel': ['melk', 'kaas', 'yoghurt', 'boter', 'room', 'kwark'],
            'granen': ['rijst', 'pasta', 'brood', 'meel', 'havermout', 'couscous'],
            'kruiden': ['zout', 'peper', 'basilicum', 'oregano', 'peterselie', 'tijm', 'rozemarijn'],
            'oliën': ['olijfolie', 'boter', 'margarine', 'olie']
        };

        for (const [category, ingredients] of Object.entries(categories)) {
            if (ingredients.some(ingredient => name.includes(ingredient))) {
                return category;
            }
        }

        return 'overig';
    }

    async ensureIngredientExists(ingredientData) {
        const normalizedName = ingredientData.name;
        
        // Check cache first
        if (this.ingredientCache.has(normalizedName)) {
            return this.ingredientCache.get(normalizedName);
        }

        try {
            // Try to insert new ingredient
            const result = await pool.query(`
                INSERT INTO ingredienten (naam, category, unit)
                VALUES ($1, $2, $3)
                ON CONFLICT (naam) DO NOTHING
                RETURNING id
            `, [
                normalizedName,
                this.guessCategory(normalizedName),
                ingredientData.unit || this.guessUnit(normalizedName)
            ]);

            let ingredientId;
            
            if (result.rows.length > 0) {
                // New ingredient created
                ingredientId = result.rows[0].id;
                this.addedIngredients++;
                console.log(`➕ Added new ingredient: ${normalizedName}`);
            } else {
                // Ingredient already exists, get its ID
                const existingResult = await pool.query(
                    'SELECT id FROM ingredienten WHERE naam = $1',
                    [normalizedName]
                );
                
                if (existingResult.rows.length > 0) {
                    ingredientId = existingResult.rows[0].id;
                } else {
                    console.error(`Failed to find or create ingredient: ${normalizedName}`);
                    return null;
                }
            }

            // Update cache
            this.ingredientCache.set(normalizedName, ingredientId);
            return ingredientId;

        } catch (error) {
            console.error(`Error ensuring ingredient exists (${normalizedName}):`, error.message);
            return null;
        }
    }

    async linkIngredientToRecipe(recipeId, ingredientId, ingredientData) {
        try {
            await pool.query(`
                INSERT INTO recept_ingredienten (recept_id, ingredient_id, hoeveelheid, eenheid)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT (recept_id, ingredient_id) DO NOTHING
            `, [
                recipeId,
                ingredientId,
                ingredientData.amount,
                ingredientData.unit
            ]);

            return true;
        } catch (error) {
            console.error(`Error linking ingredient to recipe:`, error.message);
            return false;
        }
    }

    logMessage(type, message) {
        this.log.push({
            timestamp: new Date().toISOString(),
            type,
            message
        });
    }

    async generateReport() {
        const report = {
            timestamp: new Date().toISOString(),
            summary: {
                processed_recipes: this.processedRecipes,
                added_ingredients: this.addedIngredients,
                created_links: this.createdLinks,
                errors: this.errors
            },
            detailed_log: this.log
        };

        // Get final counts from database
        const ingredientCount = await pool.query('SELECT COUNT(*) FROM ingredienten');
        const linkCount = await pool.query('SELECT COUNT(*) FROM recept_ingredienten');
        const recipeWithIngredientsCount = await pool.query(`
            SELECT COUNT(DISTINCT r.id) 
            FROM recepten r 
            JOIN recept_ingredienten ri ON r.id = ri.recept_id
        `);

        report.final_stats = {
            total_ingredients: parseInt(ingredientCount.rows[0].count),
            total_links: parseInt(linkCount.rows[0].count),
            recipes_with_linked_ingredients: parseInt(recipeWithIngredientsCount.rows[0].count)
        };

        // Save report
        const reportPath = path.join(__dirname, 'ingredient_linking_report.json');
        fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));

        // Display summary
        console.log('\n📊 === INGREDIENT LINKING REPORT ===');
        console.log(`Processed recipes: ${report.summary.processed_recipes}`);
        console.log(`Added ingredients: ${report.summary.added_ingredients}`);
        console.log(`Created links: ${report.summary.created_links}`);
        console.log(`Errors encountered: ${report.summary.errors}`);
        console.log('\n📈 === FINAL DATABASE STATS ===');
        console.log(`Total ingredients: ${report.final_stats.total_ingredients}`);
        console.log(`Total recipe-ingredient links: ${report.final_stats.total_links}`);
        console.log(`Recipes with ingredients: ${report.final_stats.recipes_with_linked_ingredients}`);
        console.log(`\n📄 Detailed report saved to: ${reportPath}`);
        console.log('\n✅ Ingredient linking completed successfully!');
    }
}

// Utility functions
function testIngredientParsing() {
    const linker = new IngredientLinker();
    
    const testIngredients = [
        "250 gram gehakt",
        "2 uien",
        "1 tl zout",
        "3 el olijfolie",
        "een snufje peper",
        "500ml melk",
        "2 paprika's (rood)",
        "verse peterselie"
    ];

    console.log('\n🧪 Testing ingredient parsing:');
    for (const ingredient of testIngredients) {
        const parsed = linker.parseIngredientLine(ingredient);
        console.log(`"${ingredient}" →`, parsed);
    }
}

// Main execution
if (require.main === module) {
    // Check for test flag
    if (process.argv.includes('--test-parsing')) {
        testIngredientParsing();
        process.exit(0);
    }

    const linker = new IngredientLinker();
    linker.run().catch(console.error);
}

module.exports = IngredientLinker;