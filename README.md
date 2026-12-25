
# Master Kitchen – Recipe Finder Website

## Introduction
Master Kitchen is a responsive recipe discovery and sharing
website developed using Python Flask, SQLite, HTML, CSS and JavaScript.

## Features
- User registration and login
- Password hashing
- Recipe creation, editing and deletion
- Main and related recipe photo uploads
- YouTube cooking videos
- Recipe search by name and ingredients
- Cuisine and dietary filters
- Favorite recipes
- User ratings and comments
- Recipe detail pages
- REST API
- Responsive design

## Technologies
- Python
- Flask
- Flask-SQLAlchemy
- Flask-Login
- SQLite
- HTML5
- CSS3
- JavaScript

## Installation

1. Install Python 3.
2. Open the project folder in Terminal.
3. Create a virtual environment.

   python3 -m venv venv

4. Activate it.

   source venv/bin/activate

5. Install dependencies.

   pip install -r requirements.txt

6. Run the project.

   python app.py

7. Open your browser on this computer.

   http://localhost:5001

   To use a Master Kitchen name on this Mac, add this line to `/etc/hosts`:

   ```
   127.0.0.1 master-kitchen.local
   ```

   Then open `http://master-kitchen.local:5001`. You can edit `/etc/hosts`
   with `sudo nano /etc/hosts`; this alias works only on this computer.

   To open the site on another device connected to the same Wi-Fi, use this
   computer's local network IP address, for example:

   http://192.168.1.20:5001

   On macOS, find the local IP in System Settings > Wi-Fi > Details, or run
   `ipconfig getifaddr en0` in Terminal. Allow incoming connections for Python
   in the firewall if prompted. The development server is intended for a
   trusted local network only; do not expose port 5001 to the public internet.

## Database
SQLite database is initialized automatically when the
application starts.

## User Registration
Open Register, enter your username, email and password,
then log in.

## Search Recipes
Use the homepage search bar or the Recipes page.
Search by recipe name or available ingredients.

## Add Recipe
Register and log in, then select Add Recipe.
Enter recipe details, upload an image and optionally
add a YouTube cooking video URL.

## API
GET /api/recipes
GET /api/recipes/1

## Security
Passwords are hashed using Werkzeug.
SQLAlchemy ORM is used for database operations.
Image uploads are restricted by extension and size.

## Deploy on Render
1. Push this project to a GitHub repository.
2. In the Render Dashboard, choose **New > Blueprint** and connect the repository.
3. Render will use `render.yaml` to build and start the web service. Open the generated `onrender.com` URL after deployment.

The included Blueprint uses a free web service for testing. Render free services have ephemeral filesystems, so the local SQLite database and uploaded images can be lost when the service restarts, spins down, or redeploys. The local database file is not deployed with the repository; a fresh database is initialized on first start.

For persistent recipe data, create a Render Postgres database and set its connection URL as the web service's `DATABASE_URL`. Free Postgres databases expire after 30 days; use a paid database for long-term data. Uploaded images also need persistent storage, such as a paid disk or external object storage.

## Note
Set a strong SECRET_KEY environment variable before
deploying the application publicly.
# MASTER_KITCHEN
