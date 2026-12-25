
import os
import re
from datetime import datetime
from fractions import Fraction
from urllib.parse import urlparse, parse_qs

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, jsonify, abort
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)
from werkzeug.security import (
    generate_password_hash as _generate_password_hash,
    check_password_hash,
)
from werkzeug.utils import secure_filename

app = Flask(__name__, template_folder=".", static_folder="static")


def generate_password_hash(password):
    return _generate_password_hash(password, method="pbkdf2:sha256")


app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "change-this-development-secret"
)
database_url = os.environ.get("DATABASE_URL")
if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url or "sqlite:///master_kitchen.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"


# DATABASE MODELS

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    recipes = db.relationship("Recipe", backref="author", lazy=True)
    favorites = db.relationship("Favorite", backref="user", lazy=True)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)


class Recipe(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    ingredients = db.Column(db.Text, nullable=False)
    instructions = db.Column(db.Text, nullable=False)

    image = db.Column(db.String(255))
    video_url = db.Column(db.String(500))

    cuisine = db.Column(db.String(80))
    category = db.Column(db.String(80))
    dietary = db.Column(db.String(40), default="Vegetarian")
    difficulty = db.Column(db.String(30), default="Easy")

    prep_time = db.Column(db.Integer, default=0)
    cook_time = db.Column(db.Integer, default=0)
    servings = db.Column(db.Integer, default=2)

    nutrition = db.Column(db.Text)
    featured = db.Column(db.Boolean, default=False)

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    comments = db.relationship(
        "Comment", backref="recipe",
        cascade="all, delete-orphan", lazy=True
    )

    ratings = db.relationship(
        "Rating", backref="recipe",
        cascade="all, delete-orphan", lazy=True
    )

    favorites = db.relationship(
        "Favorite", backref="recipe",
        cascade="all, delete-orphan", lazy=True
    )

    photos = db.relationship(
        "RecipePhoto", backref="recipe",
        cascade="all, delete-orphan", lazy=True,
        order_by="RecipePhoto.id"
    )

    @property
    def total_time(self):
        return self.prep_time + self.cook_time

    @property
    def average_rating(self):
        if not self.ratings:
            return 0
        return round(
            sum(r.score for r in self.ratings) / len(self.ratings), 1
        )


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipe.id"))

    __table_args__ = (
        db.UniqueConstraint("user_id", "recipe_id"),
    )


class RecipePhoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    image = db.Column(db.String(255), nullable=False)
    recipe_id = db.Column(
        db.Integer, db.ForeignKey("recipe.id"), nullable=False
    )


class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipe.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship("User")


class Rating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    score = db.Column(db.Integer, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipe.id"))

    __table_args__ = (
        db.UniqueConstraint("user_id", "recipe_id"),
        db.CheckConstraint("score >= 1 AND score <= 5"),
    )


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# HELPERS

def allowed_file(filename):
    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def get_youtube_embed(url):
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""

        if host in ("youtu.be", "www.youtu.be"):
            video_id = parsed.path.strip("/")
        elif host in ("youtube.com", "www.youtube.com", "m.youtube.com"):
            if parsed.path == "/watch":
                video_id = parse_qs(parsed.query).get("v", [""])[0]
            elif parsed.path.startswith(("/embed/", "/shorts/")):
                video_id = parsed.path.split("/")[2]
            else:
                return None
        else:
            return None

        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            return video_id

    except (ValueError, IndexError):
        pass

    return None


def validate_image_file(file):
    if not allowed_file(file.filename):
        raise ValueError("Only PNG, JPG, JPEG and WEBP images are allowed.")


def save_image(file):
    if not file or not file.filename:
        return None

    validate_image_file(file)

    filename = secure_filename(file.filename)
    unique_name = f"{datetime.utcnow().timestamp()}_{filename}"

    file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
    return unique_name


def recipe_image_url(image_name):
    if not image_name:
        return "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=600"
    if image_name.startswith("http://") or image_name.startswith("https://"):
        return image_name
    return url_for("static", filename="uploads/" + image_name)


def clean_instruction_step(step):
    return re.sub(r"^\s*(?:step\s*)?\d+[\.\):\-]\s*", "", step, flags=re.IGNORECASE)


def format_measurements(text):
    pattern = r"(?P<amount>\d+(?:\s+\d+/\d+|\s*/\s*\d+|\.\d+)?)\s*(?P<unit>tsp|tbsp)\b"

    def expand_unit(match):
        amount = match.group("amount")
        unit = "teaspoon" if match.group("unit").lower() == "tsp" else "tablespoon"
        try:
            quantity = sum(
                (Fraction(part) for part in amount.split()),
                Fraction()
            )
        except (ValueError, ZeroDivisionError):
            quantity = Fraction(2)
        plural = "s" if quantity > 1 else ""
        return f"{amount} {unit}{plural}"

    return re.sub(pattern, expand_unit, text, flags=re.IGNORECASE)


def format_ingredient(text):
    formatted = format_measurements(text)
    return re.sub(
        r"^(\s*)([a-z])",
        lambda match: f"{match.group(1)}{match.group(2).upper()}",
        formatted,
        count=1
    )


def format_ingredients(text):
    return "\n".join(format_ingredient(line) for line in text.splitlines())


@app.context_processor
def inject_image_helper():
    return {
        "recipe_image_url": recipe_image_url,
        "clean_instruction_step": clean_instruction_step,
        "format_measurements": format_measurements,
        "format_ingredient": format_ingredient,
        "format_ingredients": format_ingredients,
    }


def get_recipe_form():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    ingredients = request.form.get("ingredients", "").strip()
    instructions = request.form.get("instructions", "").strip()

    if not all([title, description, ingredients, instructions]):
        raise ValueError("Please fill all required recipe fields.")

    if len(title) > 150 or len(description) > 3000:
        raise ValueError("Recipe title or description is too long.")

    try:
        prep = int(request.form.get("prep_time", 0))
        cook = int(request.form.get("cook_time", 0))
        servings = int(request.form.get("servings", 2))
    except ValueError:
        raise ValueError("Time and servings must be numbers.")

    if not (0 <= prep <= 1440 and 0 <= cook <= 1440):
        raise ValueError("Cooking times must be between 0 and 1440 minutes.")

    if not (1 <= servings <= 100):
        raise ValueError("Servings must be between 1 and 100.")

    video_url = request.form.get("video_url", "").strip()

    if video_url and not get_youtube_embed(video_url):
        raise ValueError("Please enter a valid YouTube video URL.")

    return {
        "title": title,
        "description": description,
        "ingredients": ingredients,
        "instructions": instructions,
        "cuisine": request.form.get("cuisine", "Indian"),
        "category": request.form.get("category", "Main Course"),
        "dietary": request.form.get("dietary", "Vegetarian"),
        "difficulty": request.form.get("difficulty", "Easy"),
        "prep_time": prep,
        "cook_time": cook,
        "servings": servings,
        "nutrition": request.form.get("nutrition", "").strip(),
        "video_url": video_url,
    }


# HOME

@app.route("/")
def home():
    featured = Recipe.query.order_by(
        Recipe.featured.desc(), Recipe.created_at.desc()
    ).limit(8).all()

    categories = [
        "Indian", "South Indian", "North Indian",
        "Chinese", "Italian", "American"
    ]

    return render_template(
        "index.html",
        featured=featured,
        categories=categories
    )


# REGISTER

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or len(username) > 80:
            flash("Enter a valid username.", "danger")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
        elif User.query.filter(
            db.or_(User.username == username, User.email == email)
        ).first():
            flash("Username or email already exists.", "danger")
        else:
            user = User(
                username=username,
                email=email,
                password=generate_password_hash(password)
            )

            db.session.add(user)
            db.session.commit()

            flash("Registration successful. Please log in.", "success")
            return redirect(url_for("login"))

    return render_template("register.html")


# LOGIN

@app.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.form.get("next") or request.args.get("next", "")
    parsed_next_url = urlparse(next_url)
    if (
        parsed_next_url.scheme
        or parsed_next_url.netloc
        or not parsed_next_url.path.startswith("/")
        or parsed_next_url.path.startswith("//")
        or "\\" in parsed_next_url.path
    ):
        next_url = None

    if current_user.is_authenticated:
        return redirect(next_url or url_for("home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(next_url or url_for("home"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


# LOGOUT

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out successfully.", "success")
    return redirect(url_for("home"))


# RECIPE LIST AND SEARCH

@app.route("/recipes")
def recipes():
    search = request.args.get("search", "").strip()
    cuisine = request.args.get("cuisine", "").strip()
    dietary = request.args.get("dietary", "").strip()
    category = request.args.get("category", "").strip()

    query = Recipe.query

    if search:
        for word in search.split():
            term = f"%{word}%"
            query = query.filter(
                db.or_(
                    Recipe.title.ilike(term),
                    Recipe.description.ilike(term),
                    Recipe.ingredients.ilike(term)
                )
            )

    if cuisine:
        query = query.filter_by(cuisine=cuisine)

    if dietary:
        query = query.filter_by(dietary=dietary)

    if category:
        query = query.filter_by(category=category)

    recipe_list = query.order_by(Recipe.created_at.desc()).all()

    return render_template(
        "recipes.html",
        recipes=recipe_list,
        search=search
    )


# RECIPE DETAILS

@app.route("/recipe/<int:recipe_id>")
def recipe_detail(recipe_id):
    recipe = db.get_or_404(Recipe, recipe_id)

    related = []
    cuisines = [
        "Indian", "South Indian", "North Indian",
        "Chinese", "Italian", "American"
    ]
    for cuisine in cuisines:
        related_recipe = Recipe.query.filter(
            Recipe.id != recipe.id,
            Recipe.cuisine == cuisine
        ).order_by(Recipe.created_at.desc(), Recipe.id.desc()).first()
        if related_recipe:
            related.append(related_recipe)

    user_rating = None

    if current_user.is_authenticated:
        user_rating = Rating.query.filter_by(
            user_id=current_user.id,
            recipe_id=recipe.id
        ).first()

    return render_template(
        "recipe_detail.html",
        recipe=recipe,
        related=related,
        video_id=get_youtube_embed(recipe.video_url or ""),
        user_rating=user_rating
    )


# ADD RECIPE

@app.route("/add-recipe", methods=["GET", "POST"])
@login_required
def add_recipe():
    if request.method == "POST":
        try:
            data = get_recipe_form()
            image_file = request.files.get("image")

            if not image_file or not image_file.filename:
                raise ValueError("Please upload a recipe image.")
            validate_image_file(image_file)

            image = save_image(image_file)

            recipe = Recipe(**data, image=image, user_id=current_user.id)

            db.session.add(recipe)
            db.session.commit()

            flash("Recipe added successfully!", "success")
            return redirect(url_for("recipe_detail", recipe_id=recipe.id))

        except ValueError as error:
            flash(str(error), "danger")

    return render_template("add_recipe.html")


# EDIT RECIPE

@app.route("/edit-recipe/<int:recipe_id>", methods=["GET", "POST"])
@login_required
def edit_recipe(recipe_id):
    recipe = db.get_or_404(Recipe, recipe_id)

    if recipe.user_id != current_user.id:
        abort(403)

    if request.method == "POST":
        try:
            data = get_recipe_form()
            image_file = request.files.get("image")
            if image_file and image_file.filename:
                validate_image_file(image_file)
            if image_file and image_file.filename:
                new_image = save_image(image_file)
                if recipe.image:
                    old_path = os.path.join(
                        app.config["UPLOAD_FOLDER"], recipe.image
                    )
                    if os.path.exists(old_path):
                        os.remove(old_path)
                recipe.image = new_image

            for key, value in data.items():
                setattr(recipe, key, value)

            db.session.commit()

            flash("Recipe updated successfully.", "success")
            return redirect(url_for("recipe_detail", recipe_id=recipe.id))

        except ValueError as error:
            flash(str(error), "danger")

    return render_template("edit_recipe.html", recipe=recipe)


# DELETE RECIPE

@app.route("/delete-recipe/<int:recipe_id>", methods=["POST"])
@login_required
def delete_recipe(recipe_id):
    recipe = db.get_or_404(Recipe, recipe_id)

    if recipe.user_id != current_user.id:
        abort(403)

    if recipe.image:
        path = os.path.join(app.config["UPLOAD_FOLDER"], recipe.image)
        if os.path.exists(path):
            os.remove(path)

    for photo in recipe.photos:
        path = os.path.join(app.config["UPLOAD_FOLDER"], photo.image)
        if os.path.exists(path):
            os.remove(path)

    db.session.delete(recipe)
    db.session.commit()

    flash("Recipe deleted.", "success")
    return redirect(url_for("recipes"))


# FAVORITES

@app.route("/favorite/<int:recipe_id>", methods=["POST"])
@login_required
def toggle_favorite(recipe_id):
    recipe = db.get_or_404(Recipe, recipe_id)

    favorite = Favorite.query.filter_by(
        user_id=current_user.id,
        recipe_id=recipe.id
    ).first()

    if favorite:
        db.session.delete(favorite)
        message = "Removed from favorites."
    else:
        db.session.add(
            Favorite(user_id=current_user.id, recipe_id=recipe.id)
        )
        message = "Added to favorites."

    db.session.commit()
    flash(message, "success")

    return redirect(request.referrer or url_for("recipes"))


@app.route("/favorites")
@login_required
def favorites():
    saved = Favorite.query.filter_by(user_id=current_user.id).all()
    return render_template("favorites.html", favorites=saved)


# COMMENTS

@app.route("/comment/<int:recipe_id>", methods=["POST"])
@login_required
def add_comment(recipe_id):
    recipe = db.get_or_404(Recipe, recipe_id)
    content = request.form.get("content", "").strip()

    if not content or len(content) > 1000:
        flash("Comment must contain 1–1000 characters.", "danger")
    else:
        comment = Comment(
            content=content,
            user_id=current_user.id,
            recipe_id=recipe.id
        )
        db.session.add(comment)
        db.session.commit()
        flash("Comment added.", "success")

    return redirect(url_for("recipe_detail", recipe_id=recipe.id))


# RATINGS

@app.route("/rate/<int:recipe_id>", methods=["POST"])
@login_required
def rate_recipe(recipe_id):
    recipe = db.get_or_404(Recipe, recipe_id)

    try:
        score = int(request.form.get("score", 0))
    except ValueError:
        score = 0

    if score not in range(1, 6):
        flash("Select a rating from 1 to 5.", "danger")
    else:
        rating = Rating.query.filter_by(
            user_id=current_user.id,
            recipe_id=recipe.id
        ).first()

        if rating:
            rating.score = score
        else:
            db.session.add(
                Rating(
                    score=score,
                    user_id=current_user.id,
                    recipe_id=recipe.id
                )
            )

        db.session.commit()
        flash("Thank you for rating!", "success")

    return redirect(url_for("recipe_detail", recipe_id=recipe.id))


# USER PROFILE

@app.route("/profile")
@login_required
def profile():
    my_recipes = Recipe.query.filter_by(user_id=current_user.id).all()
    return render_template("profile.html", recipes=my_recipes)


# API

@app.route("/api/recipes")
def api_recipes():
    recipes_list = Recipe.query.all()

    return jsonify([
        {
            "id": r.id,
            "title": r.title,
            "description": r.description,
            "image": recipe_image_url(r.image),
            "cuisine": r.cuisine,
            "category": r.category,
            "dietary": r.dietary,
            "prep_time": r.prep_time,
            "cook_time": r.cook_time,
            "total_time": r.total_time,
            "rating": r.average_rating,
            "url": url_for("recipe_detail", recipe_id=r.id)
        }
        for r in recipes_list
    ])


@app.route("/api/recipes/<int:recipe_id>")
def api_recipe_detail(recipe_id):
    r = db.get_or_404(Recipe, recipe_id)

    return jsonify({
        "id": r.id,
        "title": r.title,
        "description": r.description,
        "ingredients": [format_ingredient(line) for line in r.ingredients.splitlines()],
        "instructions": [format_measurements(line) for line in r.instructions.splitlines()],
        "cuisine": r.cuisine,
        "category": r.category,
        "dietary": r.dietary,
        "image": recipe_image_url(r.image),
        "photos": [recipe_image_url(photo.image) for photo in r.photos],
        "video_url": r.video_url,
        "prep_time": r.prep_time,
        "cook_time": r.cook_time,
        "servings": r.servings,
        "nutrition": r.nutrition,
        "rating": r.average_rating
    })


# DATABASE INITIALIZATION AND SAMPLE RECIPES

def initialize_database():
    db.create_all()

    categories = [
        "Indian", "South Indian", "North Indian",
        "Chinese", "Italian", "American"
    ]

    for name in categories:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))

    if Recipe.query.count() == 0:
        samples = [
            Recipe(
                title="Masala Dosa",
                description="Crispy South Indian dosa filled with spiced potato masala.",
                ingredients="Rice - 2 cups\nUrad dal - 1/2 cup\nPotatoes - 3\nOnion - 1\nSalt - to taste\nOil - 2 tbsp",
                instructions="1. Soak rice and urad dal.\n2. Grind into a smooth batter and ferment overnight.\n3. Boil and mash potatoes.\n4. Prepare potato masala with onions and spices.\n5. Spread dosa batter on a hot pan.\n6. Add potato masala and fold.\n7. Serve with chutney and sambar.",
                cuisine="South Indian",
                category="Breakfast",
                dietary="Vegetarian",
                difficulty="Medium",
                prep_time=30,
                cook_time=20,
                servings=3,
                image="https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=900&q=80",
                featured=True
            ),
            Recipe(
                title="Paneer Butter Masala",
                description="Rich and creamy North Indian paneer curry.",
                ingredients="Paneer - 250g\nTomatoes - 3\nButter - 2 tbsp\nCream - 1/4 cup\nOnion - 1\nSpices - as needed",
                instructions="1. Chop tomatoes and onions.\n2. Cook with spices.\n3. Blend into a smooth gravy.\n4. Add butter and cream.\n5. Add paneer cubes.\n6. Simmer for 5 minutes.\n7. Serve hot with naan.",
                cuisine="North Indian",
                category="Main Course",
                dietary="Vegetarian",
                difficulty="Easy",
                prep_time=15,
                cook_time=25,
                servings=4,
                image="https://images.unsplash.com/photo-1604908176997-125f25cc6f3d?auto=format&fit=crop&w=900&q=80",
                featured=True
            ),
            Recipe(
                title="Vegetable Fried Rice",
                description="Chinese-style rice tossed with fresh vegetables and sauces.",
                ingredients="Cooked rice - 2 cups\nCarrot - 1\nBeans - 1/2 cup\nSpring onion - 2\nSoy sauce - 1 tbsp\nPepper - 1 tsp",
                instructions="1. Heat oil in a wok.\n2. Add chopped vegetables.\n3. Stir fry on high heat.\n4. Add cooked rice.\n5. Add soy sauce and pepper.\n6. Toss well and serve.",
                cuisine="Chinese",
                category="Main Course",
                dietary="Vegetarian",
                difficulty="Easy",
                prep_time=15,
                cook_time=10,
                servings=2,
                image="https://images.unsplash.com/photo-1512058564366-18510be2db19?auto=format&fit=crop&w=900&q=80",
                featured=True
            ),
            Recipe(
                title="Italian Pasta",
                description="Delicious pasta with a homemade tomato sauce.",
                ingredients="Pasta - 200g\nTomatoes - 3\nGarlic - 3 cloves\nOlive oil - 2 tbsp\nBasil - 1 tsp",
                instructions="1. Boil pasta until tender.\n2. Heat olive oil.\n3. Add garlic and tomatoes.\n4. Cook into a sauce.\n5. Add basil and seasoning.\n6. Mix pasta with sauce.\n7. Serve warm.",
                cuisine="Italian",
                category="Main Course",
                dietary="Vegetarian",
                difficulty="Easy",
                prep_time=10,
                cook_time=20,
                servings=2,
                image="https://images.unsplash.com/photo-1551183053-bf91a1d81141?auto=format&fit=crop&w=900&q=80",
                featured=True
            ),
            Recipe(
                title="Classic American Pancakes",
                description="Soft and fluffy pancakes perfect for breakfast.",
                ingredients="Flour - 1 cup\nMilk - 1 cup\nEgg - 1\nSugar - 2 tbsp\nBaking powder - 1 tsp\nButter - 1 tbsp",
                instructions="1. Mix flour, sugar and baking powder.\n2. Add milk and egg.\n3. Whisk until smooth.\n4. Heat a pan and add butter.\n5. Pour batter into small circles.\n6. Flip when bubbles appear.\n7. Serve with syrup.",
                cuisine="American",
                category="Breakfast",
                dietary="Vegetarian",
                difficulty="Easy",
                prep_time=10,
                cook_time=15,
                servings=3,
                image="https://images.unsplash.com/photo-1528207776546-365bb710ee93?auto=format&fit=crop&w=900&q=80",
                featured=True
            )
        ]

        db.session.add_all(samples)
    db.session.commit()


with app.app_context():
    initialize_database()


@app.errorhandler(403)
def forbidden(error):
    return "You are not allowed to perform this action.", 403


@app.errorhandler(404)
def not_found(error):
    return render_template("base.html"), 404


@app.errorhandler(413)
def file_too_large(error):
    return "Image exceeds the 5 MB upload limit.", 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=False)
