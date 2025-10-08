#!/usr/bin/env node

/**
 * Titel Opschoon Script voor WeekPlanner
 * 
 * Dit script haalt alle recepten op uit PostgreSQL en:
 * 1. Detecteert onlogische titels (te kort, generiek, test woorden)
 * 2. Genereert nieuwe titels op basis van ingrediënten en beschrijving
 * 3. Update de database met verbeterde titels
 * 4. Toont uitgebreide logging van alle wijzigingen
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

class TitleCleaner {
    constructor() {
        this.processedRecipes = 0;
        this.updatedTitles = 0;
        this.skippedRecipes = 0;
        this.errors = 0;
        this.changeLog = [];
        
        // Lists of problematic words and patterns
        this.problematicWords = [
            'test', 'recept', 'gerecht', 'maaltijd', 'eten', 'voedsel',
            'undefined', 'null', 'untitled', 'recipe', 'dish', 'meal',
            '123', '456', 'abc', 'aaa', 'bbb', 'xxx', 'temp'
        ];
        
        this.genericWords = [
            'lekker', 'heerlijk', 'makkelijk', 'simpel', 'snel', 'basic',
            'standaard', 'gewoon', 'normaal', 'basis', 'eenvoudig'
        ];
    }

    async run() {
        console.log('🧹 Starting title cleaning process...');
        
        try {
            await this.processAllRecipes();
            await this.generateReport();
        } catch (error) {
            console.error('❌ Fatal error:', error);
            process.exit(1);
        } finally {
            await pool.end();
        }
    }

    async processAllRecipes() {
        console.log('📚 Loading recipes...');
        
        const result = await pool.query(`
            SELECT id, title, ingredients, instructions 
            FROM recepten 
            ORDER BY id
        `);
        
        console.log(`Found ${result.rows.length} recipes to analyze`);
        
        for (const recipe of result.rows) {
            try {
                await this.processSingleRecipe(recipe);
                this.processedRecipes++;
                
                if (this.processedRecipes % 25 === 0) {
                    console.log(`📊 Processed ${this.processedRecipes}/${result.rows.length} recipes...`);
                }
            } catch (error) {
                console.error(`❌ Error processing recipe ${recipe.id}:`, error.message);
                this.errors++;
            }
        }
    }

    async processSingleRecipe(recipe) {
        const originalTitle = recipe.title || '';
        
        // Check if title needs improvement
        if (!this.isOnlogischeTitel(originalTitle)) {
            this.skippedRecipes++;
            return;
        }

        // Generate new title
        const newTitle = this.genereerTitel(recipe.ingredients, recipe.instructions, originalTitle);
        
        if (newTitle && newTitle !== originalTitle) {
            // Update database
            await this.updateRecipeTitle(recipe.id, newTitle);
            
            // Log the change
            this.logTitleChange(recipe.id, originalTitle, newTitle, 
                this.getChangeReason(originalTitle));
            
            this.updatedTitles++;
            console.log(`🔄 Updated recipe ${recipe.id}: "${originalTitle}" → "${newTitle}"`);
        } else {
            this.skippedRecipes++;
        }
    }

    isOnlogischeTitel(titel) {
        if (!titel || typeof titel !== 'string') {
            return true;
        }

        const cleanTitle = titel.trim().toLowerCase();
        
        // Too short
        if (cleanTitle.length < 3) {
            return true;
        }
        
        // Too long (likely description)
        if (cleanTitle.length > 100) {
            return true;
        }
        
        // Contains problematic words
        if (this.problematicWords.some(word => cleanTitle.includes(word))) {
            return true;
        }
        
        // Only numbers
        if (/^\d+$/.test(cleanTitle)) {
            return true;
        }
        
        // Only special characters or very short
        if (/^[^a-zA-Z]*$/.test(cleanTitle)) {
            return true;
        }
        
        // Too generic (only generic words)
        const words = cleanTitle.split(/\s+/);
        if (words.length <= 2 && words.every(word => 
            this.genericWords.includes(word) || word.length <= 2)) {
            return true;
        }
        
        // Starts with article and very short
        if (/^(de|het|een|the|a|an)\s+\w{1,4}$/.test(cleanTitle)) {
            return true;
        }
        
        return false;
    }

    genereerTitel(ingredienten, beschrijving, oudeTitel) {
        try {
            // Extract main ingredients
            const mainIngredients = this.extractMainIngredients(ingredienten);
            
            // Extract cooking method from description
            const cookingMethod = this.extractCookingMethod(beschrijving);
            
            // Generate title based on available information
            let newTitle = this.constructTitle(mainIngredients, cookingMethod, beschrijving);
            
            // Fallback strategies
            if (!newTitle || newTitle.length < 5) {
                newTitle = this.generateFallbackTitle(ingredienten, beschrijving, oudeTitel);
            }
            
            // Final cleanup and validation
            newTitle = this.cleanupGeneratedTitle(newTitle);
            
            return newTitle;
            
        } catch (error) {
            console.error('Error generating title:', error);
            return this.generateFallbackTitle(ingredienten, beschrijving, oudeTitel);
        }
    }

    extractMainIngredients(ingredientsString) {
        if (!ingredientsString) return [];

        const lines = ingredientsString.split(/[\n;]+/).map(line => line.trim());
        const ingredients = [];
        
        for (const line of lines.slice(0, 8)) { // Only check first 8 ingredients
            const ingredient = this.parseIngredientName(line);
            if (ingredient) {
                ingredients.push(ingredient);
            }
        }

        // Prioritize main ingredients (proteins, carbs, main vegetables)
        const priorityIngredients = ingredients.filter(ing => 
            this.isMainIngredient(ing)
        );

        return priorityIngredients.length > 0 ? priorityIngredients.slice(0, 3) : ingredients.slice(0, 3);
    }

    parseIngredientName(line) {
        if (!line || line.length < 2) return null;

        // Remove quantities and units
        let ingredient = line
            .replace(/^\d+([.,]\d+)?\s*/, '') // Remove number at start
            .replace(/^\w*\s*(gram|ml|tl|el|kopje|blik|zakje|stuk)\s+/i, '') // Remove unit
            .replace(/^\d+\s*/, '') // Remove remaining numbers
            .replace(/^[-*•]\s*/, '') // Remove bullet points
            .trim();

        // Remove common descriptors
        ingredient = ingredient
            .replace(/^(verse|gedroogde|fijngesneden|gehakte|gesneden)\s+/i, '')
            .replace(/\s*\([^)]*\)/g, '') // Remove parentheses
            .replace(/,$/, '') // Remove trailing comma
            .trim();

        if (ingredient.length < 2) return null;

        // Normalize common ingredients
        const normalizations = {
            'ui': 'ui', 'uien': 'ui', 'uie': 'ui',
            'tomaat': 'tomaat', 'tomaten': 'tomaat',
            'paprika': 'paprika', "paprika's": 'paprika',
            'kip': 'kip', 'kipfilet': 'kip', 'kippenvlees': 'kip',
            'gehakt': 'gehakt', 'rundergehakt': 'gehakt',
            'pasta': 'pasta', 'spaghetti': 'pasta', 'penne': 'pasta',
            'rijst': 'rijst', 'basmatirijst': 'rijst'
        };

        return normalizations[ingredient.toLowerCase()] || ingredient.toLowerCase();
    }

    isMainIngredient(ingredient) {
        const mainIngredientTypes = [
            // Proteins
            'kip', 'gehakt', 'vis', 'zalm', 'tonijn', 'ei', 'eieren',
            'kaas', 'mozzarella', 'parmezaan', 'feta',
            
            // Main carbs
            'pasta', 'spaghetti', 'penne', 'tagliatelle',
            'rijst', 'aardappel', 'aardappels', 'brood',
            
            // Main vegetables
            'tomaat', 'paprika', 'courgette', 'aubergine',
            'broccoli', 'bloemkool', 'spinazie'
        ];

        return mainIngredientTypes.includes(ingredient);
    }

    extractCookingMethod(description) {
        if (!description) return null;

        const methods = {
            'bakken': ['gebakken', 'bakken', 'bak', 'pan'],
            'koken': ['gekookt', 'koken', 'kook', 'water'],
            'ovenschotel': ['oven', 'ovenschaal', 'gratineren'],
            'roerbak': ['roerbak', 'wok', 'roeren'],
            'grillen': ['grill', 'gegrild', 'barbecue'],
            'stoven': ['stoven', 'gestoofd', 'sudderen'],
            'salade': ['salade', 'rauw', 'dressing'],
            'soep': ['soep', 'bouillon', 'püreren']
        };

        const lowerDesc = description.toLowerCase();
        
        for (const [method, keywords] of Object.entries(methods)) {
            if (keywords.some(keyword => lowerDesc.includes(keyword))) {
                return method;
            }
        }

        return null;
    }

    constructTitle(ingredients, cookingMethod, description) {
        if (!ingredients || ingredients.length === 0) {
            return null;
        }

        // Strategy 1: Method + main ingredient(s)
        if (cookingMethod && ingredients.length >= 1) {
            if (cookingMethod === 'ovenschotel') {
                return `${this.capitalizeFirst(ingredients[0])} ovenschotel`;
            } else if (cookingMethod === 'salade') {
                return `${this.capitalizeFirst(ingredients[0])} salade`;
            } else if (cookingMethod === 'soep') {
                return `${this.capitalizeFirst(ingredients[0])} soep`;
            } else if (cookingMethod === 'roerbak') {
                return `${this.capitalizeFirst(ingredients[0])} roerbak`;
            }
        }

        // Strategy 2: Main ingredient combination
        if (ingredients.length >= 2) {
            return `${this.capitalizeFirst(ingredients[0])} met ${ingredients[1]}`;
        }

        // Strategy 3: Single main ingredient + generic term
        if (ingredients.length === 1) {
            const mainIng = ingredients[0];
            if (this.isProtein(mainIng)) {
                return `${this.capitalizeFirst(mainIng)} gerecht`;
            } else if (this.isCarb(mainIng)) {
                return `${this.capitalizeFirst(mainIng)} met groenten`;
            } else {
                return `${this.capitalizeFirst(mainIng)} recept`;
            }
        }

        return null;
    }

    generateFallbackTitle(ingredientsString, description, oldTitle) {
        // Try to extract any meaningful words from old title
        if (oldTitle && oldTitle.length > 3) {
            const cleanOld = oldTitle.replace(/[^a-zA-Z\s]/g, '').trim();
            if (cleanOld.length >= 5 && !this.isOnlogischeTitel(cleanOld)) {
                return this.capitalizeFirst(cleanOld);
            }
        }

        // Extract first meaningful ingredient
        if (ingredientsString) {
            const firstLine = ingredientsString.split(/[\n;]/)[0];
            const ingredient = this.parseIngredientName(firstLine);
            if (ingredient) {
                return `${this.capitalizeFirst(ingredient)} gerecht`;
            }
        }

        // Extract from description
        if (description) {
            const words = description.toLowerCase()
                .replace(/[^a-zA-Z\s]/g, ' ')
                .split(/\s+/)
                .filter(word => word.length > 3 && 
                    !this.problematicWords.includes(word) &&
                    !this.genericWords.includes(word))
                .slice(0, 2);
            
            if (words.length > 0) {
                return this.capitalizeFirst(words.join(' '));
            }
        }

        // Ultimate fallback
        return 'Heerlijk gerecht';
    }

    cleanupGeneratedTitle(title) {
        if (!title) return null;

        // Basic cleanup
        title = title.trim()
            .replace(/\s+/g, ' ') // Multiple spaces to single
            .replace(/^[^a-zA-Z]*/, '') // Remove leading non-letters
            .replace(/[^a-zA-Z\s]*$/, ''); // Remove trailing non-letters

        // Capitalize first letter
        title = this.capitalizeFirst(title);

        // Ensure reasonable length
        if (title.length > 60) {
            title = title.substring(0, 57) + '...';
        }

        return title.length >= 3 ? title : null;
    }

    isProtein(ingredient) {
        const proteins = ['kip', 'gehakt', 'vis', 'zalm', 'tonijn', 'ei', 'kaas'];
        return proteins.includes(ingredient);
    }

    isCarb(ingredient) {
        const carbs = ['pasta', 'rijst', 'aardappel', 'brood'];
        return carbs.includes(ingredient);
    }

    capitalizeFirst(str) {
        if (!str) return '';
        return str.charAt(0).toUpperCase() + str.slice(1).toLowerCase();
    }

    getChangeReason(originalTitle) {
        if (!originalTitle) return 'empty_title';
        
        const cleanTitle = originalTitle.trim().toLowerCase();
        
        if (cleanTitle.length < 3) return 'too_short';
        if (this.problematicWords.some(word => cleanTitle.includes(word))) return 'problematic_words';
        if (/^\d+$/.test(cleanTitle)) return 'only_numbers';
        if (/^[^a-zA-Z]*$/.test(cleanTitle)) return 'no_letters';
        
        return 'generic_or_unclear';
    }

    async updateRecipeTitle(recipeId, newTitle) {
        await pool.query(
            'UPDATE recepten SET title = $1, updated_at = CURRENT_TIMESTAMP WHERE id = $2',
            [newTitle, recipeId]
        );
    }

    logTitleChange(recipeId, oldTitle, newTitle, reason) {
        this.changeLog.push({
            recipe_id: recipeId,
            old_title: oldTitle,
            new_title: newTitle,
            reason: reason,
            timestamp: new Date().toISOString()
        });
    }

    async generateReport() {
        const report = {
            timestamp: new Date().toISOString(),
            summary: {
                processed_recipes: this.processedRecipes,
                updated_titles: this.updatedTitles,
                skipped_recipes: this.skippedRecipes,
                errors: this.errors,
                success_rate: this.processedRecipes > 0 ? 
                    ((this.updatedTitles / this.processedRecipes) * 100).toFixed(2) + '%' : '0%'
            },
            change_statistics: this.generateChangeStatistics(),
            detailed_changes: this.changeLog
        };

        // Save report
        const reportPath = path.join(__dirname, 'title_cleanup_report.json');
        fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));

        // Display summary
        console.log('\n📊 === TITLE CLEANUP REPORT ===');
        console.log(`Processed recipes: ${report.summary.processed_recipes}`);
        console.log(`Updated titles: ${report.summary.updated_titles}`);
        console.log(`Skipped recipes: ${report.summary.skipped_recipes}`);
        console.log(`Errors encountered: ${report.summary.errors}`);
        console.log(`Success rate: ${report.summary.success_rate}`);
        
        console.log('\n📈 === CHANGE REASONS ===');
        for (const [reason, count] of Object.entries(report.change_statistics)) {
            console.log(`${reason}: ${count} changes`);
        }
        
        console.log(`\n📄 Detailed report saved to: ${reportPath}`);
        
        if (this.updatedTitles > 0) {
            console.log('\n🔄 === SAMPLE CHANGES ===');
            this.changeLog.slice(0, 5).forEach(change => {
                console.log(`Recipe ${change.recipe_id}: "${change.old_title}" → "${change.new_title}"`);
            });
            
            if (this.changeLog.length > 5) {
                console.log(`... and ${this.changeLog.length - 5} more changes (see report file)`);
            }
        }
        
        console.log('\n✅ Title cleanup completed successfully!');
    }

    generateChangeStatistics() {
        const stats = {};
        
        for (const change of this.changeLog) {
            const reason = change.reason;
            stats[reason] = (stats[reason] || 0) + 1;
        }
        
        return stats;
    }
}

// Utility function for testing
function testTitleGeneration() {
    const cleaner = new TitleCleaner();
    
    const testCases = [
        {
            title: 'test',
            ingredients: '250 gram gehakt\n2 uien\n1 blik tomaten',
            description: 'Gebakken gehakt met uien en tomaten'
        },
        {
            title: '123',
            ingredients: 'kipfilet\npasta\npesto',
            description: 'Pasta met kip en pesto uit de oven'
        },
        {
            title: '',
            ingredients: 'zalm\nrijst\nbroccoli',
            description: 'Gezonde maaltijd met zalm'
        }
    ];

    console.log('\n🧪 Testing title generation:');
    for (const test of testCases) {
        const isProblematic = cleaner.isOnlogischeTitel(test.title);
        const newTitle = cleaner.genereerTitel(test.ingredients, test.description, test.title);
        
        console.log(`\nOriginal: "${test.title}" (problematic: ${isProblematic})`);
        console.log(`Ingredients: ${test.ingredients.split('\n').join(', ')}`);
        console.log(`Generated: "${newTitle}"`);
    }
}

// Main execution
if (require.main === module) {
    // Check for test flag
    if (process.argv.includes('--test-generation')) {
        testTitleGeneration();
        process.exit(0);
    }

    const cleaner = new TitleCleaner();
    cleaner.run().catch(console.error);
}

module.exports = TitleCleaner;