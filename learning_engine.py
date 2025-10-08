"""
Advanced Learning Engine voor WeekPlanner
AI-powered recommendations gebaseerd op gebruikersgedrag en community data
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_, desc
import json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from collections import defaultdict, Counter
import logging

logger = logging.getLogger(__name__)

class LearningEngine:
    """Advanced AI learning engine voor gepersonaliseerde aanbevelingen"""
    
    def __init__(self):
        self.tfidf_vectorizer = None
        self.recipe_features = None
        self.recipe_similarity_matrix = None
        self.user_preferences = defaultdict(dict)
        self.global_patterns = defaultdict(dict)
        self.initialized = False
    
    def initialize(self):
        """Initialize the learning engine"""
        try:
            self._load_global_patterns()
            self._initialize_recipe_similarity()
            self.initialized = True
            logger.info("🧠 Learning engine initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize learning engine: {e}")
    
    def _load_global_patterns(self):
        """Load global learning patterns from database"""
        from database_postgresql import SessionLocal
        from models_postgresql import GlobalLearningData
        
        db = SessionLocal()
        try:
            patterns = db.query(GlobalLearningData).all()
            for pattern in patterns:
                self.global_patterns[pattern.data_type][pattern.data_key] = {
                    'value': pattern.data_value,
                    'confidence': float(pattern.confidence_score),
                    'sample_size': pattern.sample_size
                }
        finally:
            db.close()
    
    def _initialize_recipe_similarity(self):
        """Initialize recipe similarity matrix using TF-IDF"""
        from database_postgresql import SessionLocal
        from models_postgresql import Recept
        
        db = SessionLocal()
        try:
            recipes = db.query(Recept).filter(
                Recept.is_public == True,
                Recept.is_approved == True
            ).all()
            
            if not recipes:
                return
            
            # Create text corpus from recipes
            corpus = []
            self.recipe_ids = []
            
            for recipe in recipes:
                text = f"{recipe.title} {recipe.ingredients or ''} {recipe.cuisine_type or ''} {recipe.meal_type or ''}"
                corpus.append(text.lower())
                self.recipe_ids.append(recipe.id)
            
            # Create TF-IDF matrix
            self.tfidf_vectorizer = TfidfVectorizer(
                max_features=1000,
                stop_words='english',
                ngram_range=(1, 2)
            )
            
            self.recipe_features = self.tfidf_vectorizer.fit_transform(corpus)
            self.recipe_similarity_matrix = cosine_similarity(self.recipe_features)
            
            logger.info(f"📊 Recipe similarity matrix created for {len(recipes)} recipes")
            
        except Exception as e:
            logger.error(f"Failed to initialize recipe similarity: {e}")
        finally:
            db.close()
    
    def log_recipe_view(self, user_id: int, recipe_id: int):
        """Log recipe view for learning"""
        self._update_user_preference(user_id, 'recipe_views', recipe_id, 1.0)
        self._update_global_pattern('popular_recipes', recipe_id, 1.0)
    
    def log_search(self, user_id: int, search_term: str, result_count: int):
        """Log search behavior for learning"""
        self._update_user_preference(user_id, 'search_terms', search_term, 1.0)
        self._update_global_pattern('search_patterns', search_term, result_count)
    
    def log_favorite_action(self, user_id: int, recipe_id: int, action: str):
        """Log favorite action (add/remove)"""
        value = 2.0 if action == 'add' else -1.0
        self._update_user_preference(user_id, 'favorites', recipe_id, value)
        self._update_global_pattern('popular_recipes', recipe_id, value)
    
    def process_feedback(self, user_id: int, feedback_data: Dict[str, Any]):
        """Process user feedback for learning"""
        recipe_id = feedback_data['recept_id']
        value = feedback_data['waarde']
        suggestion_type = feedback_data['suggestie_type']
        
        # Update user preferences
        self._update_user_preference(user_id, f'feedback_{suggestion_type}', recipe_id, value)
        
        # Update global patterns
        self._update_global_pattern('feedback_patterns', f"{suggestion_type}_{recipe_id}", value)
    
    def _update_user_preference(self, user_id: int, preference_type: str, key: str, value: float):
        """Update user preference in database"""
        from database_postgresql import SessionLocal
        from models_postgresql import UserLearningData
        
        db = SessionLocal()
        try:
            # Check if preference exists
            existing = db.query(UserLearningData).filter(
                and_(
                    UserLearningData.gebruiker_id == user_id,
                    UserLearningData.data_type == preference_type,
                    UserLearningData.data_key == str(key)
                )
            ).first()
            
            if existing:
                # Update existing preference
                current_value = existing.data_value.get('value', 0)
                count = existing.data_value.get('count', 1)
                
                new_value = (current_value * count + value) / (count + 1)
                existing.data_value = {
                    'value': new_value,
                    'count': count + 1,
                    'last_updated': datetime.now().isoformat()
                }
                existing.confidence_score = min(1.0, count / 10)  # Confidence increases with more data
            else:
                # Create new preference
                new_preference = UserLearningData(
                    gebruiker_id=user_id,
                    data_type=preference_type,
                    data_key=str(key),
                    data_value={
                        'value': value,
                        'count': 1,
                        'last_updated': datetime.now().isoformat()
                    },
                    confidence_score=0.1
                )
                db.add(new_preference)
            
            db.commit()
        finally:
            db.close()
    
    def _update_global_pattern(self, pattern_type: str, key: str, value: float):
        """Update global pattern in database"""
        from database_postgresql import SessionLocal
        from models_postgresql import GlobalLearningData
        
        db = SessionLocal()
        try:
            # Check if pattern exists
            existing = db.query(GlobalLearningData).filter(
                and_(
                    GlobalLearningData.data_type == pattern_type,
                    GlobalLearningData.data_key == str(key)
                )
            ).first()
            
            if existing:
                # Update existing pattern
                current_value = existing.data_value.get('value', 0)
                sample_size = existing.sample_size
                
                new_value = (current_value * sample_size + value) / (sample_size + 1)
                existing.data_value = {
                    'value': new_value,
                    'last_updated': datetime.now().isoformat()
                }
                existing.sample_size = sample_size + 1
                existing.confidence_score = min(1.0, sample_size / 100)
            else:
                # Create new pattern
                new_pattern = GlobalLearningData(
                    data_type=pattern_type,
                    data_key=str(key),
                    data_value={
                        'value': value,
                        'last_updated': datetime.now().isoformat()
                    },
                    sample_size=1,
                    confidence_score=0.01
                )
                db.add(new_pattern)
            
            db.commit()
        finally:
            db.close()
    
    def get_seasonal_recommendations(self, user_id: Optional[int] = None, month: int = None, limit: int = 10) -> List[Dict]:
        """Get seasonal recipe recommendations"""
        if not month:
            month = datetime.now().month
        
        from database_postgresql import SessionLocal
        from models_postgresql import Recept
        
        # Determine season
        season = self._get_season_from_month(month)
        
        db = SessionLocal()
        try:
            # Get recipes for the season
            query = db.query(Recept).filter(
                Recept.is_public == True,
                Recept.is_approved == True,
                or_(Recept.season == season, Recept.season == 'all')
            )
            
            # Add user preference weighting if user is provided
            if user_id:
                user_preferences = self._get_user_preferences(user_id)
                # Order by user preferences and popularity
                recipes = query.order_by(desc(Recept.popularity_score)).limit(limit * 2).all()
                
                # Score recipes based on user preferences
                scored_recipes = []
                for recipe in recipes:
                    score = self._calculate_user_recipe_score(recipe, user_preferences)
                    scored_recipes.append((recipe, score))
                
                # Sort by score and take top recipes
                scored_recipes.sort(key=lambda x: x[1], reverse=True)
                recommendations = [recipe for recipe, score in scored_recipes[:limit]]
            else:
                # Just use popularity for anonymous users
                recommendations = query.order_by(desc(Recept.popularity_score)).limit(limit).all()
            
            return [self._format_recipe_recommendation(recipe, 'seasonal') for recipe in recommendations]
            
        finally:
            db.close()
    
    def get_personalized_recommendations(self, user_id: int, limit: int = 10) -> List[Dict]:
        """Get personalized recommendations based on user behavior"""
        user_preferences = self._get_user_preferences(user_id)
        
        from database_postgresql import SessionLocal
        from models_postgresql import Recept
        
        db = SessionLocal()
        try:
            # Get all available recipes
            recipes = db.query(Recept).filter(
                Recept.is_public == True,
                Recept.is_approved == True
            ).limit(limit * 3).all()  # Get more to filter from
            
            # Score recipes based on user preferences
            scored_recipes = []
            for recipe in recipes:
                score = self._calculate_user_recipe_score(recipe, user_preferences)
                scored_recipes.append((recipe, score))
            
            # Sort by score and take top recipes
            scored_recipes.sort(key=lambda x: x[1], reverse=True)
            recommendations = [recipe for recipe, score in scored_recipes[:limit]]
            
            return [self._format_recipe_recommendation(recipe, 'personalized') for recipe in recommendations]
            
        finally:
            db.close()
    
    def get_similar_recipes(self, recipe_id: int, user_id: Optional[int] = None, limit: int = 5) -> List[Dict]:
        """Get similar recipes using content-based filtering"""
        if not self.recipe_similarity_matrix is not None:
            return []
        
        try:
            # Find recipe index
            recipe_idx = self.recipe_ids.index(recipe_id)
            
            # Get similarity scores
            similarity_scores = self.recipe_similarity_matrix[recipe_idx]
            
            # Get top similar recipes (excluding the recipe itself)
            similar_indices = np.argsort(similarity_scores)[::-1][1:limit+1]
            similar_recipe_ids = [self.recipe_ids[idx] for idx in similar_indices]
            
            # Get recipe objects
            from database_postgresql import SessionLocal
            from models_postgresql import Recept
            
            db = SessionLocal()
            try:
                similar_recipes = db.query(Recept).filter(
                    Recept.id.in_(similar_recipe_ids)
                ).all()
                
                return [self._format_recipe_recommendation(recipe, 'similar') for recipe in similar_recipes]
            finally:
                db.close()
                
        except (ValueError, IndexError) as e:
            logger.warning(f"Could not find similar recipes for {recipe_id}: {e}")
            return []
    
    def _get_user_preferences(self, user_id: int) -> Dict[str, Any]:
        """Get user preferences from database"""
        from database_postgresql import SessionLocal
        from models_postgresql import UserLearningData
        
        db = SessionLocal()
        try:
            preferences = db.query(UserLearningData).filter(
                UserLearningData.gebruiker_id == user_id
            ).all()
            
            user_prefs = defaultdict(dict)
            for pref in preferences:
                user_prefs[pref.data_type][pref.data_key] = {
                    'value': pref.data_value.get('value', 0),
                    'confidence': float(pref.confidence_score),
                    'count': pref.data_value.get('count', 1)
                }
            
            return dict(user_prefs)
        finally:
            db.close()
    
    def _calculate_user_recipe_score(self, recipe, user_preferences: Dict[str, Any]) -> float:
        """Calculate score for recipe based on user preferences"""
        score = 0.0
        
        # Base popularity score
        score += float(recipe.popularity_score or 0) * 0.3
        
        # Recipe views preference
        if 'recipe_views' in user_preferences:
            if str(recipe.id) in user_preferences['recipe_views']:
                score += user_preferences['recipe_views'][str(recipe.id)]['value'] * 0.2
        
        # Favorites preference (stronger weight)
        if 'favorites' in user_preferences:
            if str(recipe.id) in user_preferences['favorites']:
                score += user_preferences['favorites'][str(recipe.id)]['value'] * 0.4
        
        # Cuisine preference
        if recipe.cuisine_type and 'cuisine_preferences' in user_preferences:
            if recipe.cuisine_type in user_preferences['cuisine_preferences']:
                score += user_preferences['cuisine_preferences'][recipe.cuisine_type]['value'] * 0.1
        
        return score
    
    def _get_season_from_month(self, month: int) -> str:
        """Convert month to season"""
        if month in [12, 1, 2]:
            return 'winter'
        elif month in [3, 4, 5]:
            return 'spring'
        elif month in [6, 7, 8]:
            return 'summer'
        else:
            return 'autumn'
    
    def _format_recipe_recommendation(self, recipe, recommendation_type: str) -> Dict[str, Any]:
        """Format recipe for recommendation response"""
        return {
            'id': recipe.id,
            'title': recipe.title,
            'ingredients': recipe.ingredients,
            'instructions': recipe.instructions,
            'difficulty_level': recipe.difficulty_level,
            'prep_time': recipe.prep_time,
            'cook_time': recipe.cook_time,
            'servings': recipe.servings,
            'cuisine_type': recipe.cuisine_type,
            'meal_type': recipe.meal_type,
            'season': recipe.season,
            'popularity_score': float(recipe.popularity_score or 0),
            'recommendation_type': recommendation_type,
            'recommended_at': datetime.now().isoformat()
        }
    
    def get_user_insights(self, user_id: int) -> Dict[str, Any]:
        """Get user behavior insights"""
        user_preferences = self._get_user_preferences(user_id)
        
        insights = {
            'favorite_cuisines': [],
            'preferred_meal_types': [],
            'cooking_frequency': 0,
            'recipe_diversity': 0,
            'seasonal_preferences': {},
            'feedback_patterns': {}
        }
        
        # Analyze favorite cuisines
        if 'recipe_views' in user_preferences:
            cuisine_scores = defaultdict(float)
            for recipe_id, data in user_preferences['recipe_views'].items():
                # You'd need to look up recipe details to get cuisine
                # This is a simplified version
                cuisine_scores['italian'] += data['value']  # Placeholder
            
            insights['favorite_cuisines'] = sorted(
                cuisine_scores.items(), 
                key=lambda x: x[1], 
                reverse=True
            )[:5]
        
        return insights
    
    def get_recipe_analytics(self, recipe_id: int) -> Dict[str, Any]:
        """Get analytics for a specific recipe"""
        from database_postgresql import SessionLocal
        from models_postgresql import Feedback, Favoriet, UserLearningData
        
        db = SessionLocal()
        try:
            # Get feedback stats
            feedback_stats = db.query(
                func.count(Feedback.id).label('total_feedback'),
                func.avg(Feedback.waarde).label('avg_rating'),
                func.sum(case([(Feedback.waarde == 1, 1)], else_=0)).label('likes'),
                func.sum(case([(Feedback.waarde == -1, 1)], else_=0)).label('dislikes')
            ).filter(Feedback.recept_id == recipe_id).first()
            
            # Get favorite count
            favorite_count = db.query(func.count(Favoriet.id)).filter(
                Favoriet.recept_id == recipe_id
            ).scalar()
            
            # Get view count from learning data
            view_count = db.query(func.sum(
                UserLearningData.data_value['count'].astext.cast(db.Integer)
            )).filter(
                and_(
                    UserLearningData.data_type == 'recipe_views',
                    UserLearningData.data_key == str(recipe_id)
                )
            ).scalar() or 0
            
            return {
                'recipe_id': recipe_id,
                'views': view_count,
                'favorites': favorite_count or 0,
                'total_feedback': feedback_stats.total_feedback or 0,
                'average_rating': float(feedback_stats.avg_rating or 0),
                'likes': feedback_stats.likes or 0,
                'dislikes': feedback_stats.dislikes or 0,
                'calculated_at': datetime.now().isoformat()
            }
            
        finally:
            db.close()

# Utility functions for backwards compatibility
def get_default_recommendations(limit: int = 10) -> List[Dict]:
    """Get default recommendations for new users"""
    from database_postgresql import SessionLocal
    from models_postgresql import Recept
    
    db = SessionLocal()
    try:
        # Get most popular recipes
        recipes = db.query(Recept).filter(
            Recept.is_public == True,
            Recept.is_approved == True
        ).order_by(desc(Recept.popularity_score)).limit(limit).all()
        
        recommendations = []
        for recipe in recipes:
            recommendations.append({
                'id': recipe.id,
                'title': recipe.title,
                'ingredients': recipe.ingredients,
                'difficulty_level': recipe.difficulty_level,
                'meal_type': recipe.meal_type,
                'popularity_score': float(recipe.popularity_score or 0),
                'recommendation_type': 'popular'
            })
        
        return recommendations
    finally:
        db.close()

if __name__ == "__main__":
    # Test learning engine
    print("Testing Learning Engine...")
    
    engine = LearningEngine()
    engine.initialize()
    
    # Test default recommendations
    default_recs = get_default_recommendations(5)
    print(f"Default recommendations: {len(default_recs)}")
    
    print("✅ Learning Engine tests completed!")