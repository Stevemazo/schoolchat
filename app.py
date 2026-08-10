from flask import Flask, render_template, make_response, redirect, url_for, request, jsonify,session, flash, send_file, make_response
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
from flask import current_app


from flask_socketio import SocketIO, emit, join_room


import zipfile
import tempfile
import base64
import requests
# from weasyprint import HTML
import os
import uuid

from mysql.connector import Error
from config import DB_CONFIG

import random

from flask import session


from io import BytesIO


app = Flask(__name__)



socketio = SocketIO(app, cors_allowed_origins="*")

online_users = {}

app.secret_key = "a4s4powerful"  # Clé secrète pour gérer les sessions


UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


CHAT_UPLOAD_FOLDER = "static/uploads/chat"
os.makedirs(CHAT_UPLOAD_FOLDER, exist_ok=True)


# ---- Fonction utilitaire pour sauvegarder les fichiers ----
def save_file(field_name):
    f = request.files.get(field_name)
    if f and f.filename:
        filename = f"{uuid.uuid4()}_{secure_filename(f.filename)}"
        path = os.path.join(UPLOAD_FOLDER, filename)
        f.save(path)
        return filename
    return None

# Connexion à la base de données MySQL
def connect_db():
    return mysql.connector.connect(**DB_CONFIG)

@app.context_processor
def inject_nom_etablissement():
    conn = connect_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT nom_etablissement FROM etablissement LIMIT 1")
    row = cur.fetchone()
    conn.close()
    nom_etablissement = row['nom_etablissement'] if row else "Nom de la boutique"
    
    return dict(nom_etablissement=nom_etablissement)


@app.context_processor
def inject_unread_messages():

    total_unread_messages = 0

    if 'parent_id' not in session and 'user_id' not in session:
        return dict(total_unread_messages=0)

    parent_id = session.get("parent_id")
    user_id = session.get("user_id")

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # =====================================================
    # ADMIN CONNECTÉ
    # =====================================================

    if user_id:

        cur.execute("""
            SELECT COUNT(*) AS total
            FROM messages m

            INNER JOIN conversation_participants cp
                ON m.conversation_id = cp.conversation_id

            WHERE cp.user_id = %s
            AND m.is_seen = 0
            AND m.sender_user_id IS NULL
        """, (user_id,))

        result = cur.fetchone()

        if result:
            total_unread_messages = result['total']

    # =====================================================
    # PARENT CONNECTÉ
    # =====================================================

    elif parent_id:

        cur.execute("""
            SELECT COUNT(*) AS total
            FROM messages m

            INNER JOIN conversation_participants cp
                ON m.conversation_id = cp.conversation_id

            WHERE cp.parent_id = %s
            AND m.is_seen = 0
            AND m.sender_parent_id IS NULL
        """, (parent_id,))

        result = cur.fetchone()

        if result:
            total_unread_messages = result['total']

    conn.close()

    return dict(
        total_unread_messages=total_unread_messages
    )


# ================= JOIN CONVERSATION =================

@socketio.on('join_conversation')
def join_conversation(data):

    conversation_id = data.get('conversation_id')

    if conversation_id:

        join_room(f"conversation_{conversation_id}")


# ================= SOCKET.IO =================

@socketio.on('connect')
def socket_connect():

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    if parent_id:

        online_users[f"parent_{parent_id}"] = True

    elif user_id:

        online_users[f"user_{user_id}"] = True

    emit(
        "online_users",
        online_users,
        broadcast=True
    )


# ================= SOCKET DISCONNECT =================

@socketio.on('disconnect')
def socket_disconnect():

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    if parent_id:

        online_users.pop(
            f"parent_{parent_id}",
            None
        )

    elif user_id:

        online_users.pop(
            f"user_{user_id}",
            None
        )

    emit(
        "online_users",
        online_users,
        broadcast=True
    )


# ================= TYPING =================
@socketio.on("typing")
def typing(data):

    conversation_id = data.get("conversation_id")

    if not conversation_id:
        return

    parent_id = session.get("parent_id")
    user_id = session.get("user_id")

    sender = "Utilisateur"

    if parent_id:
        sender = "Parent"

    elif user_id:
        sender = "Administrateur"

    emit(
        "typing",
        {
            "conversation_id": conversation_id,
            "name": sender
        },
        room=f"conversation_{conversation_id}",
        include_self=False
    )



# ================= STOP TYPING =================

@socketio.on('stop_typing')
def stop_typing(data):

    emit(
        "stop_typing",
        {
            "conversation_id": data['conversation_id']
        },
        room=f"conversation_{data['conversation_id']}",
        include_self=False
    )


# ================= MESSAGE SEEN =================

@socketio.on("message_seen")
def message_seen(data):

    conversation_id = data.get("conversation_id")

    parent_id = session.get("parent_id")
    user_id = session.get("user_id")

    conn = connect_db()
    cur = conn.cursor()

    if parent_id:

        cur.execute("""
            UPDATE messages
            SET is_seen = 1
            WHERE conversation_id = %s
            AND sender_parent_id IS NULL
        """, (conversation_id,))

    elif user_id:

        cur.execute("""
            UPDATE messages
            SET is_seen = 1
            WHERE conversation_id = %s
            AND sender_user_id IS NULL
        """, (conversation_id,))

    conn.commit()
    conn.close()

    socketio.emit(
        "messages_seen",
        {
            "conversation_id": conversation_id
        },
        room=str(conversation_id)
    )





def get_or_create_conversation(parent_id=None, user_id=None, other_parent_id=None):
    
    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # ================= PARENT ↔ ADMIN =================

    if user_id:

        cur.execute("""

            SELECT c.id
            FROM conversations c

            INNER JOIN conversation_participants cp1
                ON c.id = cp1.conversation_id

            INNER JOIN conversation_participants cp2
                ON c.id = cp2.conversation_id

            WHERE c.type='parent_admin'
            AND cp1.parent_id=%s
            AND cp2.user_id=%s

            LIMIT 1

        """, (parent_id, user_id))

        conv = cur.fetchone()

        if conv:

            conn.close()

            return conv['id']

        # créer conversation
        cur.execute("""
            INSERT INTO conversations(type)
            VALUES('parent_admin')
        """)

        conn.commit()

        conversation_id = cur.lastrowid

        cur.execute("""
            INSERT INTO conversation_participants(
                conversation_id,
                parent_id
            )
            VALUES(%s,%s)
        """, (conversation_id, parent_id))

        cur.execute("""
            INSERT INTO conversation_participants(
                conversation_id,
                user_id
            )
            VALUES(%s,%s)
        """, (conversation_id, user_id))

        conn.commit()

        conn.close()

        return conversation_id

    # ================= PARENT ↔ PARENT =================

    if other_parent_id:

        cur.execute("""

            SELECT c.id
            FROM conversations c

            INNER JOIN conversation_participants cp1
                ON c.id = cp1.conversation_id

            INNER JOIN conversation_participants cp2
                ON c.id = cp2.conversation_id

            WHERE c.type='parent_parent'
            AND cp1.parent_id=%s
            AND cp2.parent_id=%s

            LIMIT 1

        """, (parent_id, other_parent_id))

        conv = cur.fetchone()

        if conv:

            conn.close()

            return conv['id']

        cur.execute("""
            INSERT INTO conversations(type)
            VALUES('parent_parent')
        """)

        conn.commit()

        conversation_id = cur.lastrowid

        cur.execute("""
            INSERT INTO conversation_participants(
                conversation_id,
                parent_id
            )
            VALUES(%s,%s)
        """, (conversation_id, parent_id))

        cur.execute("""
            INSERT INTO conversation_participants(
                conversation_id,
                parent_id
            )
            VALUES(%s,%s)
        """, (conversation_id, other_parent_id))

        conn.commit()

        conn.close()

        return conversation_id



def generate_matricule():
    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT nom_etablissement FROM etablissement LIMIT 1")
    etab = cur.fetchone()

    prefix = etab['nom_etablissement'].replace(" ", "").upper()[:5]

    random_number = random.randint(1000, 9999)

    matricule = f"{prefix}{random_number}"

    conn.close()

    return matricule

# ---- Route d'accueil ----
@app.route('/')
def index():
    # conn = connect_db()
    # cur = conn.cursor(dictionary=True)

    # # Récupérer tous les bijoux
    # cur.execute("SELECT * FROM bijoux ORDER BY id DESC")
    # bijoux = cur.fetchall()

    # conn.close()

    # # Année actuelle pour le footer
    # from datetime import datetime
    # current_year = datetime.now().year

    return render_template('login.html')


# ----------------------- CREATION COMPTE UTILISATEUR ------------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    conn = connect_db()
    cur = conn.cursor(dictionary=True)
    # Récupérer toutes les classes pour les afficher dans le formulaire


    if request.method == 'POST':
        nom = request.form['nom']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        role = request.form['role']
        
        cur.execute("INSERT INTO users (nom, email, password, role) VALUES (%s, %s, %s, %s)", 
                    (nom, email, password, role))
        conn.commit()
        conn.close()
        flash("Inscription réussie", "success")
        return redirect(url_for('login'))
    return render_template('register.html')


# ================= AUTHENTIFICATION =================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        nom = request.form.get('nom')
        password = request.form.get('password')

        conn = connect_db()
        cur = conn.cursor(dictionary=True)

        # ================= USERS =================
        cur.execute("""
            SELECT *
            FROM users
            WHERE nom=%s
        """, (nom,))

        user = cur.fetchone()

        if user and check_password_hash(user['password'], password):

            session.clear()

            session['user_id'] = user['id']
            session['user_nom'] = user['nom']
            session['user_role'] = user['role']

            conn.close()

            return redirect(url_for('dashboard'))

        # ================= PARENTS =================
        cur.execute("""
            SELECT *
            FROM parents
            WHERE nom=%s
        """, (nom,))

        parent = cur.fetchone()

        conn.close()

        if parent and check_password_hash(parent['password'], password):

            session.clear()

            session['parent_id'] = parent['id']
            session['parent_nom'] = parent['nom']
            session['parent_prenom'] = parent['prenom']
            session['parent_email'] = parent['email']

            session['user_role'] = 'parent'

            return redirect(url_for('parent_dashboard'))

        # ================= ECHEC =================
        flash(
            "Nom d'utilisateur ou mot de passe incorrect",
            "danger"
        )

    return render_template('login.html')



@app.route('/profil', methods=['GET', 'POST'])
def profil():

    # ===================== ADMIN / USERS =====================
    if 'user_id' in session:

        conn = connect_db()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT nom, email FROM users WHERE id=%s", (session['user_id'],))
        user = cur.fetchone()

        if request.method == 'POST':

            nom = request.form['nom']
            email = request.form['email']
            password = request.form.get('password')

            if password:
                hashed = generate_password_hash(password)
                cur.execute("""
                    UPDATE users
                    SET nom=%s, email=%s, password=%s
                    WHERE id=%s
                """, (nom, email, hashed, session['user_id']))
            else:
                cur.execute("""
                    UPDATE users
                    SET nom=%s, email=%s
                    WHERE id=%s
                """, (nom, email, session['user_id']))

            conn.commit()
            conn.close()

            flash("Profil mis à jour", "success")
            return redirect(url_for('profil'))

        conn.close()
        return render_template("profil.html", user=user, type="user")

    # ===================== PARENTS =====================
    elif 'parent_id' in session:

        conn = connect_db()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT nom, prenom, email, telephone
            FROM parents
            WHERE id=%s
        """, (session['parent_id'],))

        parent = cur.fetchone()

        if request.method == 'POST':

            nom = request.form['nom']
            prenom = request.form['prenom']
            email = request.form['email']
            telephone = request.form['telephone']
            password = request.form.get('password')

            if password:
                hashed = generate_password_hash(password)
                cur.execute("""
                    UPDATE parents
                    SET nom=%s, prenom=%s, email=%s, telephone=%s, password=%s
                    WHERE id=%s
                """, (nom, prenom, email, telephone, hashed, session['parent_id']))
            else:
                cur.execute("""
                    UPDATE parents
                    SET nom=%s, prenom=%s, email=%s, telephone=%s
                    WHERE id=%s
                """, (nom, prenom, email, telephone, session['parent_id']))

            conn.commit()
            conn.close()

            flash("Profil parent mis à jour", "success")
            return redirect(url_for('profil'))

        conn.close()
        return render_template("profil.html", parent=parent, type="parent")

    # ===================== NON CONNECTÉ =====================
    return redirect(url_for('login'))


@app.route('/supprimer_compte', methods=['POST'])
def supprimer_compte():

    # ===================== USER =====================
    if 'user_id' in session:

        conn = connect_db()
        cur = conn.cursor()

        cur.execute("DELETE FROM users WHERE id=%s", (session['user_id'],))

        conn.commit()
        conn.close()

        session.clear()

        flash("Compte utilisateur supprimé", "success")
        return redirect(url_for('login'))

    # ===================== PARENT =====================
    elif 'parent_id' in session:

        conn = connect_db()
        cur = conn.cursor()

        # supprimer relations parent-enfants d'abord (propreté)
        cur.execute("DELETE FROM parent_eleves WHERE parent_id=%s", (session['parent_id'],))

        cur.execute("DELETE FROM parents WHERE id=%s", (session['parent_id'],))

        conn.commit()
        conn.close()

        session.clear()

        flash("Compte parent supprimé", "success")
        return redirect(url_for('login'))

    return redirect(url_for('login'))



# ----------------------- DECONNEXION ------------------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ----------------------- Dashboard ------------------------
@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # Infos de l'établissement
    cur.execute("SELECT nom_etablissement, adresse, commune, province FROM etablissement LIMIT 1")
    etab = cur.fetchone()
    etablissement = {
        'nom': etab['nom_etablissement'],
        'adresse': etab['adresse'],
        'commune': etab['commune'],
        'province': etab['province']
    }

    cur.execute("SELECT * FROM communiques ORDER BY id DESC LIMIT 5")
    communiques = cur.fetchall()

    conn.close()

    return render_template('dashboard.html',
        etablissement=etablissement,
        communiques=communiques
    )



# ----------------------- CRUD: ETABLISSEMENT ------------------------

@app.route('/etablissement')
def gestion_etablissement():
    conn = connect_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM etablissement")
    etablissements = cur.fetchall()
    conn.commit()

    conn.close()
    return render_template("manage_shop.html", etablissements=etablissements)


@app.route('/add_etablissement', methods=['POST'])
def add_etablissement():
    nom_etablissement = request.form['nom_etablissement']
    adresse = request.form['adresse']
    commune = request.form['commune']
    province = request.form['province']
    conn = connect_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("INSERT INTO etablissement (nom_etablissement, adresse, commune, province) VALUES (%s, %s, %s, %s)", (nom_etablissement, adresse, commune, province,))
    conn.commit()
    conn.close()
    return redirect(url_for('gestion_etablissement'))


@app.route('/delete_etablissement/<int:id>')
def delete_etablissement(id):
    conn = connect_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("DELETE FROM etablissement WHERE id = %s", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('gestion_etablissement'))


@app.route('/edit_etablissement/<int:id>', methods=['GET', 'POST'])
def edit_etablissement(id):
    conn = connect_db()
    cur = conn.cursor(dictionary=True)
    if request.method == 'POST':
        nom_etablissement = request.form['nom_etablissement']
        adresse = request.form['adresse']
        commune = request.form['commune']
        province = request.form['province']
        cur.execute("UPDATE etablissement SET nom_etablissement = %s, adresse = %s, commune = %s, province = %s WHERE id = %s", (nom_etablissement, adresse, commune, province, id))
        conn.commit()
        conn.close()
        return redirect(url_for('gestion_etablissement'))

    cur.execute("SELECT * FROM etablissement WHERE id = %s", (id,))
    etablissement = cur.fetchone()
    conn.commit()


    col_names = [desc[0] for desc in cur.description]

    conn.close()
    return render_template("edit_shop.html", etablissement=etablissement)


# ------------------- OPTIONS -------------------

@app.route('/options')
def manage_options():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT * FROM options ORDER BY id DESC")
    options = cur.fetchall()

    conn.close()

    return render_template("manage_options.html", options=options)


@app.route('/add_option', methods=['POST'])
def add_option():

    nom = request.form['nom']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("INSERT INTO options(nom) VALUES(%s)", (nom,))
    conn.commit()

    conn.close()

    flash("Option ajoutée avec succès", "success")

    return redirect(url_for('manage_options'))


@app.route('/edit_option/<int:id>', methods=['POST'])
def edit_option(id):

    nom = request.form['nom']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("UPDATE options SET nom=%s WHERE id=%s", (nom, id))
    conn.commit()

    conn.close()

    flash("Option modifiée", "success")

    return redirect(url_for('manage_options'))


@app.route('/delete_option/<int:id>')
def delete_option(id):

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM options WHERE id=%s", (id,))
    conn.commit()

    conn.close()

    flash("Option supprimée", "danger")

    return redirect(url_for('manage_options'))


# ------------------- CLASSES -------------------

@app.route('/classes')
def manage_classes():

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT * FROM classes ORDER BY id DESC")
    classes = cur.fetchall()

    conn.close()

    return render_template("manage_classes.html", classes=classes)


@app.route('/add_classe', methods=['POST'])
def add_classe():

    nom = request.form['nom']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("INSERT INTO classes(nom) VALUES(%s)", (nom,))
    conn.commit()

    conn.close()

    return redirect(url_for('manage_classes'))


@app.route('/edit_classe/<int:id>', methods=['POST'])
def edit_classe(id):

    nom = request.form['nom']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("UPDATE classes SET nom=%s WHERE id=%s", (nom, id))
    conn.commit()

    conn.close()

    return redirect(url_for('manage_classes'))


@app.route('/delete_classe/<int:id>')
def delete_classe(id):

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM classes WHERE id=%s", (id,))
    conn.commit()

    conn.close()

    return redirect(url_for('manage_classes'))


# ------------------- ELEVES -------------------

@app.route('/eleves')
def manage_eleves():

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT eleves.*, options.nom AS option_nom,
        classes.nom AS classe_nom
        FROM eleves
        LEFT JOIN options ON eleves.option_id = options.id
        LEFT JOIN classes ON eleves.classe_id = classes.id
        ORDER BY eleves.id DESC
    """)

    eleves = cur.fetchall()

    cur.execute("SELECT * FROM options")
    options = cur.fetchall()

    cur.execute("SELECT * FROM classes")
    classes = cur.fetchall()

    conn.close()

    return render_template(
        "manage_eleves.html",
        eleves=eleves,
        options=options,
        classes=classes
    )


@app.route('/add_eleve', methods=['POST'])
def add_eleve():

    nom = request.form['nom']
    postnom = request.form['postnom']
    prenom = request.form['prenom']
    sexe = request.form['sexe']
    option_id = request.form['option_id']
    classe_id = request.form['classe_id']

    matricule = generate_matricule()

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO eleves(
            nom, postnom, prenom,
            sexe, option_id,
            classe_id, matricule
        )
        VALUES(%s,%s,%s,%s,%s,%s,%s)
    """, (
        nom,
        postnom,
        prenom,
        sexe,
        option_id,
        classe_id,
        matricule
    ))

    conn.commit()

    conn.close()

    flash("Élève ajouté avec succès", "success")

    return redirect(url_for('manage_eleves'))


# ================= MODIFIER ELEVE =================

@app.route('/edit_eleve/<int:id>', methods=['POST'])
def edit_eleve(id):

    nom = request.form['nom']
    postnom = request.form['postnom']
    prenom = request.form['prenom']
    sexe = request.form['sexe']
    option_id = request.form['option_id']
    classe_id = request.form['classe_id']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        UPDATE eleves
        SET
            nom=%s,
            postnom=%s,
            prenom=%s,
            sexe=%s,
            option_id=%s,
            classe_id=%s
        WHERE id=%s
    """, (
        nom,
        postnom,
        prenom,
        sexe,
        option_id,
        classe_id,
        id
    ))

    conn.commit()
    conn.close()

    flash("Élève modifié avec succès", "success")

    return redirect(url_for('manage_eleves'))


@app.route('/delete_eleve/<int:id>')
def delete_eleve(id):

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM eleves WHERE id=%s", (id,))
    conn.commit()

    conn.close()

    return redirect(url_for('manage_eleves'))

@app.route('/communiques')
def manage_communiques():

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT * FROM communiques ORDER BY id DESC")
    communiques = cur.fetchall()

    conn.close()

    return render_template(
        "manage_communiques.html",
        communiques=communiques
    )


@app.route('/add_communique', methods=['POST'])
def add_communique():

    titre = request.form['titre']
    contenus = request.form['contenus']

    image = save_file("image")

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO communiques(
            titre,
            image,
            contenus
        )
        VALUES(%s,%s,%s)
    """, (
        titre,
        image,
        contenus
    ))

    conn.commit()

    conn.close()

    flash("Communiqué ajouté", "success")

    return redirect(url_for('manage_communiques'))


# ================= MODIFICATION =================

@app.route('/edit_communique/<int:id>', methods=['POST'])
def edit_communique(id):

    titre = request.form['titre']
    contenus = request.form['contenus']

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # récupérer ancien communiqué
    cur.execute("""
        SELECT image
        FROM communiques
        WHERE id=%s
    """, (id,))

    old = cur.fetchone()

    # nouvelle image
    image = save_file("image")

    # conserver ancienne image si vide
    if not image:
        image = old['image']

    cur.execute("""
        UPDATE communiques
        SET
            titre=%s,
            contenus=%s,
            image=%s
        WHERE id=%s
    """, (
        titre,
        contenus,
        image,
        id
    ))

    conn.commit()
    conn.close()

    flash("Communiqué modifié avec succès", "success")

    return redirect(url_for('manage_communiques'))


@app.route('/delete_communique/<int:id>')
def delete_communique(id):

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM communiques WHERE id=%s", (id,))
    conn.commit()

    conn.close()

    return redirect(url_for('manage_communiques'))

@app.route('/parents')
def manage_parents():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT * FROM parents ORDER BY id DESC")
    parents = cur.fetchall()

    conn.close()

    return render_template("manage_parents.html", parents=parents)


@app.route('/add_parent', methods=['POST'])
def add_parent():

    nom = request.form['nom']
    prenom = request.form['prenom']
    telephone = request.form['telephone']
    email = request.form['email']

    # mot de passe par défaut
    password = generate_password_hash("1234")

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO parents(nom, prenom, telephone, email, password)
        VALUES(%s,%s,%s,%s,%s)
    """, (nom, prenom, telephone, email, password))

    conn.commit()
    conn.close()

    flash("Parent ajouté avec succès", "success")

    return redirect(url_for('manage_parents'))


@app.route('/edit_parent/<int:id>', methods=['POST'])
def edit_parent(id):

    nom = request.form['nom']
    prenom = request.form['prenom']
    telephone = request.form['telephone']
    email = request.form['email']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        UPDATE parents
        SET nom=%s, prenom=%s, telephone=%s, email=%s
        WHERE id=%s
    """, (nom, prenom, telephone, email, id))

    conn.commit()
    conn.close()

    flash("Parent modifié avec succès", "success")

    return redirect(url_for('manage_parents'))


@app.route('/delete_parent/<int:id>')
def delete_parent(id):

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM parents WHERE id=%s", (id,))

    conn.commit()
    conn.close()

    flash("Parent supprimé", "danger")

    return redirect(url_for('manage_parents'))




@app.route('/mes_enfants')
def mes_enfants():

    if 'parent_id' not in session:
        return redirect(url_for('login'))

    parent_id = session['parent_id']

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # enfants déjà liés (VALIDÉS)
    cur.execute("""
        SELECT e.*
        FROM eleves e
        INNER JOIN parent_eleves pe ON pe.eleve_id = e.id
        WHERE pe.parent_id = %s
    """, (parent_id,))
    enfants = cur.fetchall()

    # liste des élèves disponibles pour demande
    cur.execute("SELECT * FROM eleves")
    eleves = cur.fetchall()

    conn.close()

    return render_template("mes_enfants.html", enfants=enfants, eleves=eleves)


@app.route('/demande_ajout_enfant', methods=['POST'])
def demande_ajout_enfant():

    if 'parent_id' not in session:
        return redirect(url_for('login'))

    parent_id = session['parent_id']
    eleve_id = request.form['eleve_id']

    conn = connect_db()
    cur = conn.cursor()

    # éviter doublons de demande
    cur.execute("""
        SELECT * FROM demandes_parent_eleves
        WHERE parent_id=%s AND eleve_id=%s AND statut='en_attente'
    """, (parent_id, eleve_id))

    if cur.fetchone():
        flash("Demande déjà envoyée", "warning")
        return redirect(url_for('mes_enfants'))

    cur.execute("""
        INSERT INTO demandes_parent_eleves(parent_id, eleve_id)
        VALUES(%s,%s)
    """, (parent_id, eleve_id))

    conn.commit()
    conn.close()

    flash("Demande envoyée à l'administration", "success")

    return redirect(url_for('mes_enfants'))


@app.route('/supprimer_enfant/<int:eleve_id>')
def supprimer_enfant(eleve_id):

    if 'parent_id' not in session:
        return redirect(url_for('login'))

    parent_id = session['parent_id']

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM parent_eleves
        WHERE parent_id=%s AND eleve_id=%s
    """, (parent_id, eleve_id))

    conn.commit()
    conn.close()

    flash("Enfant retiré de votre liste", "danger")

    return redirect(url_for('mes_enfants'))



@app.route('/admin/demandes_enfants')
def demandes_enfants():

    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT d.*, 
               p.nom AS parent_nom, p.prenom AS parent_prenom,
               e.nom AS eleve_nom, e.postnom, e.prenom AS eleve_prenom, e.matricule
        FROM demandes_parent_eleves d
        INNER JOIN parents p ON p.id = d.parent_id
        INNER JOIN eleves e ON e.id = d.eleve_id
        WHERE d.statut = 'en_attente'
        ORDER BY d.id DESC
    """)

    demandes = cur.fetchall()
    conn.close()

    return render_template("admin_demandes.html", demandes=demandes)


@app.route('/admin/accepter_demande/<int:id>')
def accepter_demande(id):

    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # récupérer demande
    cur.execute("SELECT * FROM demandes_parent_eleves WHERE id=%s", (id,))
    demande = cur.fetchone()

    if not demande:
        return redirect(url_for('demandes_enfants'))

    parent_id = demande['parent_id']
    eleve_id = demande['eleve_id']

    # ajouter dans accepter_demande juste après insertion parent_eleves

    cur.execute("""INSERT INTO notifications(parent_id, message)VALUES(%s,%s)""", (parent_id,
        "🎉 Votre demande d'ajout d'enfant a été acceptée"))


    # 1. insertion relation
    cur.execute("""
        INSERT INTO parent_eleves(parent_id, eleve_id)
        VALUES(%s,%s)
    """, (parent_id, eleve_id))

    # 2. statut accepté
    cur.execute("""
        UPDATE demandes_parent_eleves
        SET statut='accepte'
        WHERE id=%s
    """, (id,))

    conn.commit()
    conn.close()

    flash("Demande acceptée", "success")

    return redirect(url_for('demandes_enfants'))


@app.route('/admin/refuser_demande/<int:id>')
def refuser_demande(id):

    if 'user_id' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        UPDATE demandes_parent_eleves
        SET statut='rejete'
        WHERE id=%s
    """, (id,))

    conn.commit()
    conn.close()

    flash("Demande rejetée", "danger")

    return redirect(url_for('demandes_enfants'))


@app.route('/notifications')
def notifications():

    if 'parent_id' not in session:
        return jsonify([])

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT * FROM notifications
        WHERE parent_id=%s
        ORDER BY id DESC
    """, (session['parent_id'],))

    data = cur.fetchall()
    conn.close()

    return jsonify(data)



# ================= DASHBOARD PARENT =================

@app.route('/parent_dashboard')
def parent_dashboard():

    if 'parent_id' not in session:
        return redirect(url_for('login'))

    parent_id = session['parent_id']

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # ================= COMMUNIQUES =================
    cur.execute("""
        SELECT *
        FROM communiques
        ORDER BY id DESC
    """)

    communiques = cur.fetchall()

    for c in communiques:

        # ================= COMMENTAIRES =================
        cur.execute("""
            SELECT
                commentaires.*,

                parents.nom AS parent_nom,
                parents.prenom AS parent_prenom,

                users.nom AS user_nom

            FROM commentaires

            LEFT JOIN parents
            ON commentaires.parent_id = parents.id

            LEFT JOIN users
            ON commentaires.user_id = users.id

            WHERE communique_id=%s

            ORDER BY commentaires.id ASC
        """, (c['id'],))

        commentaires = cur.fetchall()

        # ================= REPONSES =================
        for cm in commentaires:

            cur.execute("""
                SELECT
                    reponses_commentaires.*,

                    parents.nom AS parent_nom,
                    parents.prenom AS parent_prenom,

                    users.nom AS user_nom

                FROM reponses_commentaires

                LEFT JOIN parents
                ON reponses_commentaires.parent_id = parents.id

                LEFT JOIN users
                ON reponses_commentaires.user_id = users.id

                WHERE commentaire_id=%s

                ORDER BY reponses_commentaires.id ASC
            """, (cm['id'],))

            cm['reponses'] = cur.fetchall()

        c['commentaires'] = commentaires

        # ================= CHECK LIKE =================
        cur.execute("""
            SELECT *
            FROM likes_communiques
            WHERE communique_id=%s
            AND parent_id=%s
        """, (
            c['id'],
            parent_id
        ))

        like = cur.fetchone()

        c['liked'] = True if like else False

    conn.close()

    return render_template(
        "parent_dashboard.html",
        communiques=communiques
    )



# ================= AJOUT COMMENTAIRE =================

@app.route('/add_commentaire', methods=['POST'])
def add_commentaire():

    data = request.get_json()

    communique_id = data.get('communique_id')
    contenu = data.get('contenu')

    if not contenu:
        return jsonify({
            "status": "error"
        })

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        INSERT INTO commentaires(
            communique_id,
            contenu,
            parent_id,
            user_id
        )
        VALUES(%s,%s,%s,%s)
    """, (
        communique_id,
        contenu,
        parent_id,
        user_id
    ))

    conn.commit()

    commentaire_id = cur.lastrowid

    nom = "Administrateur"

    if parent_id:
        cur.execute("""
            SELECT nom, prenom
            FROM parents
            WHERE id=%s
        """, (parent_id,))

        parent = cur.fetchone()

        if parent:
            nom = f"{parent['nom']} {parent['prenom']}"

    conn.close()

    return jsonify({
        "status": "success",
        "commentaire_id": commentaire_id,
        "contenu": contenu,
        "nom": nom
    })



# ================= DELETE COMMENT =================

@app.route('/delete_commentaire/<int:id>')
def delete_commentaire(id):

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT *
        FROM commentaires
        WHERE id=%s
    """, (id,))

    commentaire = cur.fetchone()

    if not commentaire:

        conn.close()

        return jsonify({
            "status": "error"
        })

    autorise = False

    # parent = ses propres commentaires
    if commentaire['parent_id'] == parent_id:
        autorise = True

    # admin = tous commentaires
    if user_id:
        autorise = True

    if not autorise:

        conn.close()

        return jsonify({
            "status": "forbidden"
        })

    # supprimer les réponses liées
    cur.execute("""
        DELETE FROM reponses_commentaires
        WHERE commentaire_id=%s
    """, (id,))

    # supprimer commentaire
    cur.execute("""
        DELETE FROM commentaires
        WHERE id=%s
    """, (id,))

    conn.commit()

    conn.close()

    return jsonify({
        "status": "success"
    })



# ================= AJOUT REPONSE =================

# ================= AJOUT REPONSE =================

@app.route('/add_reponse', methods=['POST'])
def add_reponse():

    data = request.get_json()

    communique_id = data.get('communique_id')
    commentaire_id = data.get('commentaire_id')
    contenu = data.get('contenu')

    if not contenu:

        return jsonify({
            "status": "error"
        })

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    # Vérifier connexion
    if not parent_id and not user_id:

        return jsonify({
            "status": "error",
            "message": "Non autorisé"
        })

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        INSERT INTO reponses_commentaires(
            communique_id,
            commentaire_id,
            parent_id,
            user_id,
            contenu
        )
        VALUES(%s,%s,%s,%s,%s)
    """, (
        communique_id,
        commentaire_id,
        parent_id,
        user_id,
        contenu
    ))

    conn.commit()

    reponse_id = cur.lastrowid

    nom = "Administrateur"

    # Si parent connecté
    if parent_id:

        cur.execute("""
            SELECT nom, prenom
            FROM parents
            WHERE id=%s
        """, (parent_id,))

        parent = cur.fetchone()

        if parent:
            nom = f"{parent['nom']} {parent['prenom']}"

    conn.close()

    return jsonify({
        "status": "success",
        "reponse_id": reponse_id,
        "nom": nom,
        "contenu": contenu,
        "parent_id": parent_id,
        "user_id": user_id
    })



# ================= DELETE REPONSE =================

# ================= DELETE REPONSE =================

@app.route('/delete_reponse/<int:id>')
def delete_reponse(id):

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT *
        FROM reponses_commentaires
        WHERE id=%s
    """, (id,))

    reponse = cur.fetchone()

    if not reponse:

        conn.close()

        return jsonify({
            "status": "error"
        })

    autorise = False

    # parent = ses propres réponses
    if parent_id and reponse['parent_id'] == parent_id:
        autorise = True

    # admin = toutes réponses
    if user_id:
        autorise = True

    if not autorise:

        conn.close()

        return jsonify({
            "status": "forbidden"
        })

    cur.execute("""
        DELETE FROM reponses_commentaires
        WHERE id=%s
    """, (id,))

    conn.commit()

    conn.close()

    return jsonify({
        "status": "success"
    })




# ================= MODIFIER COMMENTAIRE =================

@app.route('/edit_commentaire/<int:id>', methods=['POST'])
def edit_commentaire(id):

    parent_id = session.get('parent_id')

    data = request.get_json()

    contenu = data.get('contenu')

    if not contenu:

        return jsonify({
            "status": "error"
        })

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT *
        FROM commentaires
        WHERE id=%s
    """, (id,))

    commentaire = cur.fetchone()

    if not commentaire:

        conn.close()

        return jsonify({
            "status": "error"
        })

    # admin ne peut pas modifier
    if commentaire['parent_id'] != parent_id:

        conn.close()

        return jsonify({
            "status": "forbidden"
        })

    cur.execute("""
        UPDATE commentaires
        SET contenu=%s
        WHERE id=%s
    """, (
        contenu,
        id
    ))

    conn.commit()

    conn.close()

    return jsonify({
        "status": "success",
        "contenu": contenu
    })



# ================= MODIFIER REPONSE =================

@app.route('/edit_reponse/<int:id>', methods=['POST'])
def edit_reponse(id):

    parent_id = session.get('parent_id')

    data = request.get_json()

    contenu = data.get('contenu')

    if not contenu:

        return jsonify({
            "status": "error"
        })

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT *
        FROM reponses_commentaires
        WHERE id=%s
    """, (id,))

    reponse = cur.fetchone()

    if not reponse:

        conn.close()

        return jsonify({
            "status": "error"
        })

    # admin ne modifie pas
    if reponse['parent_id'] != parent_id:

        conn.close()

        return jsonify({
            "status": "forbidden"
        })

    cur.execute("""
        UPDATE reponses_commentaires
        SET contenu=%s
        WHERE id=%s
    """, (
        contenu,
        id
    ))

    conn.commit()

    conn.close()

    return jsonify({
        "status": "success",
        "contenu": contenu
    })



@app.route('/like_communique/<int:id>')
def like_communique(id):

    if 'parent_id' not in session:
        return jsonify({
            "status": "error"
        })

    parent_id = session.get('parent_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # vérifier like existant
    cur.execute("""
        SELECT *
        FROM likes_communiques
        WHERE communique_id=%s
        AND parent_id=%s
    """, (
        id,
        parent_id
    ))

    like = cur.fetchone()

    # ================= UNLIKE =================
    if like:

        cur.execute("""
            DELETE FROM likes_communiques
            WHERE id=%s
        """, (like['id'],))

        cur.execute("""
            UPDATE communiques
            SET likes = CASE
                WHEN likes > 0 THEN likes - 1
                ELSE 0
            END
            WHERE id=%s
        """, (id,))

        action = "unliked"

    # ================= LIKE =================
    else:

        cur.execute("""
            INSERT INTO likes_communiques(
                communique_id,
                parent_id
            )
            VALUES(%s,%s)
        """, (
            id,
            parent_id
        ))

        cur.execute("""
            UPDATE communiques
            SET likes = likes + 1
            WHERE id=%s
        """, (id,))

        action = "liked"

    conn.commit()

    # récupérer nouveau total
    cur.execute("""
        SELECT likes
        FROM communiques
        WHERE id=%s
    """, (id,))

    total = cur.fetchone()

    conn.close()

    return jsonify({
        "status": action,
        "likes": total['likes']
    })


# ================= MY CONVERSATIONS =================

@app.route('/my_conversations')
def my_conversations():

    if 'parent_id' not in session and 'user_id' not in session:
        return redirect(url_for('login'))

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    conversations = []

    # =====================================================
    # PARENT CONNECTÉ
    # =====================================================

    if parent_id:

        cur.execute("""
            SELECT DISTINCT c.id, c.type
            FROM conversations c
            INNER JOIN conversation_participants cp
                ON c.id = cp.conversation_id
            WHERE cp.parent_id = %s
        """, (parent_id,))

        convs = cur.fetchall()

        for conv in convs:

            # =====================================================
            # AUTRE PARTICIPANT
            # =====================================================

            if conv['type'] == 'parent_admin':

                cur.execute("""
                    SELECT u.id, u.nom
                    FROM conversation_participants cp
                    INNER JOIN users u
                        ON cp.user_id = u.id
                    WHERE cp.conversation_id = %s
                    LIMIT 1
                """, (conv['id'],))

                other = cur.fetchone()

                if not other:
                    continue

                nom = other['nom']
                other_id = other['id']
                other_type = "admin"

            else:

                cur.execute("""
                    SELECT p.id, p.nom, p.prenom
                    FROM conversation_participants cp
                    INNER JOIN parents p
                        ON cp.parent_id = p.id
                    WHERE cp.conversation_id = %s
                    AND p.id != %s
                    LIMIT 1
                """, (conv['id'], parent_id))

                other = cur.fetchone()

                if not other:
                    continue

                nom = f"{other['nom']} {other['prenom']}"
                other_id = other['id']
                other_type = "parent"

            # =====================================================
            # NON LUS
            # =====================================================

            cur.execute("""
                SELECT COUNT(*) AS total
                FROM messages
                WHERE conversation_id = %s
                AND is_seen = 0
                AND (
                    sender_parent_id IS NULL
                    OR sender_parent_id != %s
                )
            """, (
                conv['id'],
                parent_id
            ))

            unread = cur.fetchone()

            # =====================================================
            # DERNIER MESSAGE
            # =====================================================

            cur.execute("""
                SELECT *
                FROM messages
                WHERE conversation_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (conv['id'],))

            last_msg = cur.fetchone()

            last_message = ""
            last_time = None

            if last_msg:

                if last_msg['message']:
                    last_message = last_msg['message']

                elif last_msg['file']:
                    last_message = "📎 Fichier envoyé"

                last_time = last_msg['created_at']

            conversations.append({

                "id": conv['id'],
                "nom": nom,
                "other_id": other_id,
                "other_type": other_type,

                "online": False,

                "unread_count": unread['total'],

                "last_message": last_message,
                "last_time": last_time
            })

    # =====================================================
    # ADMIN CONNECTÉ
    # =====================================================

    elif user_id:

        cur.execute("""
            SELECT DISTINCT c.id, c.type
            FROM conversations c
            INNER JOIN conversation_participants cp
                ON c.id = cp.conversation_id
            WHERE cp.user_id = %s
        """, (user_id,))

        convs = cur.fetchall()

        for conv in convs:

            cur.execute("""
                SELECT p.id, p.nom, p.prenom
                FROM conversation_participants cp
                INNER JOIN parents p
                    ON cp.parent_id = p.id
                WHERE cp.conversation_id = %s
                LIMIT 1
            """, (conv['id'],))

            other = cur.fetchone()

            if not other:
                continue

            nom = f"{other['nom']} {other['prenom']}"
            other_id = other['id']
            other_type = "parent"

            # =====================================================
            # NON LUS
            # =====================================================

            cur.execute("""
                SELECT COUNT(*) AS total
                FROM messages
                WHERE conversation_id = %s
                AND is_seen = 0
                AND sender_user_id IS NULL
            """, (conv['id'],))

            unread = cur.fetchone()

            # =====================================================
            # DERNIER MESSAGE
            # =====================================================

            cur.execute("""
                SELECT *
                FROM messages
                WHERE conversation_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (conv['id'],))

            last_msg = cur.fetchone()

            last_message = ""
            last_time = None

            if last_msg:

                if last_msg['message']:
                    last_message = last_msg['message']

                elif last_msg['file']:
                    last_message = "📎 Fichier envoyé"

                last_time = last_msg['created_at']

            conversations.append({

                "id": conv['id'],
                "nom": nom,
                "other_id": other_id,
                "other_type": other_type,

                "online": False,

                "unread_count": unread['total'],

                "last_message": last_message,
                "last_time": last_time
            })

    # =====================================================
    # TRI
    # =====================================================

    conversations.sort(
        key=lambda x: x['last_time'] if x['last_time'] else datetime.min,
        reverse=True
    )

    conn.close()

    return render_template(
        "chat.html",
        conversations=conversations
    )






# ================= LOAD CONVERSATIONS AJAX =================

@app.route('/load_conversations')
def load_conversations():

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    conversations = []

    # =====================================================
    # PARENT
    # =====================================================

    if parent_id:

        cur.execute("""
            SELECT DISTINCT c.id, c.type
            FROM conversations c
            INNER JOIN conversation_participants cp
                ON c.id = cp.conversation_id
            WHERE cp.parent_id = %s
        """, (parent_id,))

        convs = cur.fetchall()

        for conv in convs:

            # ==========================================
            # OTHER USER
            # ==========================================

            if conv['type'] == 'parent_admin':

                cur.execute("""
                    SELECT
                        u.id,
                        u.nom
                    FROM conversation_participants cp
                    INNER JOIN users u
                        ON cp.user_id = u.id
                    WHERE cp.conversation_id = %s
                    LIMIT 1
                """, (conv['id'],))

                other = cur.fetchone()

                if not other:
                    continue

                nom = other['nom']
                other_type = "admin"

            else:

                cur.execute("""
                    SELECT
                        p.id,
                        p.nom,
                        p.prenom
                    FROM conversation_participants cp
                    INNER JOIN parents p
                        ON cp.parent_id = p.id
                    WHERE cp.conversation_id = %s
                    AND p.id != %s
                    LIMIT 1
                """, (conv['id'], parent_id))

                other = cur.fetchone()

                if not other:
                    continue

                nom = f"{other['nom']} {other['prenom']}"
                other_type = "parent"

            # ==========================================
            # UNREAD
            # ==========================================

            cur.execute("""
                SELECT COUNT(*) AS total
                FROM messages
                WHERE conversation_id = %s
                AND is_seen = 0
                AND sender_parent_id IS NULL
            """, (conv['id'],))

            unread = cur.fetchone()

            # ==========================================
            # LAST MESSAGE
            # ==========================================

            cur.execute("""
                SELECT message, file, created_at
                FROM messages
                WHERE conversation_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (conv['id'],))

            last = cur.fetchone()

            last_message = ""
            last_time = ""

            if last:

                if last['message']:
                    last_message = last['message']

                elif last['file']:
                    last_message = "📎 Fichier envoyé"

                if last['created_at']:
                    last_time = last['created_at'].strftime("%Y-%m-%d %H:%M:%S")

            conversations.append({
                "id": conv['id'],
                "nom": nom,
                "other_type": other_type,
                "unread_count": unread['total'],
                "last_message": last_message,
                "last_time": last_time
            })

    # =====================================================
    # ADMIN
    # =====================================================

    elif user_id:

        cur.execute("""
            SELECT DISTINCT c.id, c.type
            FROM conversations c
            INNER JOIN conversation_participants cp
                ON c.id = cp.conversation_id
            WHERE cp.user_id = %s
        """, (user_id,))

        convs = cur.fetchall()

        for conv in convs:

            cur.execute("""
                SELECT
                    p.id,
                    p.nom,
                    p.prenom
                FROM conversation_participants cp
                INNER JOIN parents p
                    ON cp.parent_id = p.id
                WHERE cp.conversation_id = %s
                LIMIT 1
            """, (conv['id'],))

            other = cur.fetchone()

            if not other:
                continue

            nom = f"{other['nom']} {other['prenom']}"

            # ==========================================
            # UNREAD
            # ==========================================

            cur.execute("""
                SELECT COUNT(*) AS total
                FROM messages
                WHERE conversation_id = %s
                AND is_seen = 0
                AND sender_user_id IS NULL
            """, (conv['id'],))

            unread = cur.fetchone()

            # ==========================================
            # LAST MESSAGE
            # ==========================================

            cur.execute("""
                SELECT message, file, created_at
                FROM messages
                WHERE conversation_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (conv['id'],))

            last = cur.fetchone()

            last_message = ""
            last_time = ""

            if last:

                if last['message']:
                    last_message = last['message']

                elif last['file']:
                    last_message = "📎 Fichier envoyé"

                if last['created_at']:
                    last_time = last['created_at'].strftime("%Y-%m-%d %H:%M:%S")

            conversations.append({
                "id": conv['id'],
                "nom": nom,
                "other_type": "parent",
                "unread_count": unread['total'],
                "last_message": last_message,
                "last_time": last_time
            })

    conn.close()

    conversations.sort(
        key=lambda x: x['last_time'],
        reverse=True
    )

    return jsonify({
        "conversations": conversations
    })


# ================= GET MESSAGES =================

# ================= GET MESSAGES =================

@app.route('/get_messages/<int:conversation_id>')
def get_messages(conversation_id):

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    # =====================================================
    # CHECK CONVERSATION
    # =====================================================

    cur.execute(
        "SELECT id FROM conversations WHERE id = %s",
        (conversation_id,)
    )

    conv = cur.fetchone()

    if not conv:
        conn.close()

        return jsonify({
            "messages": []
        })

    # =====================================================
    # LOAD MESSAGES
    # =====================================================

    cur.execute("""
        SELECT
            m.*,
            p.nom AS parent_nom,
            p.prenom AS parent_prenom,
            u.nom AS user_nom

        FROM messages m

        LEFT JOIN parents p
            ON m.sender_parent_id = p.id

        LEFT JOIN users u
            ON m.sender_user_id = u.id

        WHERE m.conversation_id = %s

        ORDER BY m.id ASC
    """, (conversation_id,))

    rows = cur.fetchall()

    # =====================================================
    # MARK AS SEEN
    # =====================================================

    if parent_id:

        cur.execute("""
            UPDATE messages
            SET
                is_seen = 1,
                seen_at = NOW()

            WHERE conversation_id = %s
            AND sender_parent_id IS NULL
            AND is_seen = 0
        """, (conversation_id,))

    elif user_id:

        cur.execute("""
            UPDATE messages
            SET
                is_seen = 1,
                seen_at = NOW()

            WHERE conversation_id = %s
            AND sender_user_id IS NULL
            AND is_seen = 0
        """, (conversation_id,))

    conn.commit()

    # =====================================================
    # SOCKET : MESSAGE SEEN
    # =====================================================

    socketio.emit(
        "messages_seen",
        {
            "conversation_id": conversation_id
        },
        room=f"conversation_{conversation_id}"
    )

    # =====================================================
    # FORMAT JSON
    # =====================================================

    messages = []

    for msg in rows:

        # ==========================================
        # MINE
        # ==========================================

        mine = False

        if parent_id and msg['sender_parent_id'] == parent_id:
            mine = True

        if user_id and msg['sender_user_id'] == user_id:
            mine = True

        # ==========================================
        # FILE URL
        # ==========================================

        file_url = None

        if msg['file']:

            file_url = url_for(
                'static',
                filename=f"uploads/chat/{msg['file']}"
            )

        # ==========================================
        # SENDER NAME
        # ==========================================

        sender_name = "Utilisateur"

        if msg['parent_nom']:

            sender_name = f"{msg['parent_nom']} {msg['parent_prenom']}"

        elif msg['user_nom']:

            sender_name = msg['user_nom']

        # ==========================================
        # DATE FORMAT
        # ==========================================

        message_time = ""

        if msg['created_at']:

            message_time = msg['created_at'].strftime("%H:%M")

        # ==========================================
        # MESSAGE DELETED
        # ==========================================

        message_text = msg['message']

        if msg['is_deleted'] == 1:

            message_text = "Message supprimé"

        # ==========================================
        # PUSH MESSAGE
        # ==========================================

        messages.append({

            "id": msg['id'],

            "message": message_text,

            "file": msg['file'],

            "file_url": file_url,

            "file_type": msg['file_type'],

            "mine": mine,

            "sender_name": sender_name,

            "seen": bool(msg['is_seen']),

            "delivered": bool(msg['delivered']),

            "edited": bool(msg['edited']),

            "is_deleted": bool(msg['is_deleted']),

            "date": message_time
        })

    conn.close()

    return jsonify({
        "messages": messages
    })



# ================= SEND MESSAGE =================
@app.route('/send_message', methods=['POST'])
def send_message():

    try:

        conversation_id = request.form.get('conversation_id')
        message = request.form.get('message', '').strip()

        parent_id = session.get('parent_id')
        user_id = session.get('user_id')

        file = request.files.get('file')

        if not conversation_id:
            return jsonify({
                "status": "error",
                "message": "Conversation invalide"
            }), 400

        if not message and (not file or file.filename == ""):
            return jsonify({
                "status": "error",
                "message": "Le message est vide"
            }), 400

        filename = None
        file_type = None

        # ==================================================
        # UPLOAD FICHIER
        # ==================================================

        if file and file.filename != "":

            original_filename = secure_filename(file.filename)

            extension = original_filename.rsplit('.', 1)[-1].lower()

            unique_name = f"{uuid.uuid4().hex}.{extension}"

            upload_folder = os.path.join(
                app.root_path,
                'static',
                'uploads',
                'chat'
            )

            os.makedirs(upload_folder, exist_ok=True)

            save_path = os.path.join(upload_folder, unique_name)

            file.save(save_path)

            filename = unique_name

            # ==================================================
            # TYPE FICHIER
            # ==================================================

            if extension in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                file_type = 'image'

            elif extension in [
                'pdf',
                'doc',
                'docx',
                'xls',
                'xlsx',
                'txt',
                'zip',
                'rar'
            ]:
                file_type = 'document'

            elif extension in ['mp4', 'avi', 'mov']:
                file_type = 'video'

            elif extension in ['mp3', 'wav', 'ogg']:
                file_type = 'audio'

            else:
                file_type = 'file'

        # ==================================================
        # DATABASE
        # ==================================================

        conn = connect_db()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            INSERT INTO messages(
                conversation_id,
                sender_parent_id,
                sender_user_id,
                message,
                file,
                file_type,
                is_seen,
                delivered,
                created_at
            )
            VALUES(%s,%s,%s,%s,%s,%s,0,0,NOW())
        """, (
            conversation_id,
            parent_id if parent_id else None,
            user_id if user_id else None,
            message,
            filename,
            file_type
        ))

        conn.commit()

        message_id = cur.lastrowid

        # ==================================================
        # NOM EXPEDITEUR
        # ==================================================

        sender_name = "Utilisateur"

        if parent_id:

            cur.execute("""
                SELECT nom, prenom
                FROM parents
                WHERE id = %s
            """, (parent_id,))

            parent = cur.fetchone()

            if parent:
                sender_name = f"{parent['nom']} {parent['prenom']}"

        elif user_id:

            cur.execute("""
                SELECT nom
                FROM users
                WHERE id = %s
            """, (user_id,))

            user = cur.fetchone()

            if user:
                sender_name = user['nom']

        current_time = datetime.now().strftime("%H:%M")

        # ==================================================
        # SOCKET MESSAGE
        # ==================================================

        socketio.emit(
            "new_message",
            {
                "message_id": message_id,
                "conversation_id": int(conversation_id),

                # IMPORTANT
                "message": message if message else "",

                "file": filename,
                "file_type": file_type,

                "sender_name": sender_name,

                "sender_id": parent_id if parent_id else user_id,

                "sender_type": "parent" if parent_id else "admin",

                # IMPORTANT
                "mine": True,

                "time": current_time,
                "date": current_time,

                # IMPORTANT
                "is_seen": 0,
                "delivered": 0
            },
            room=str(conversation_id)
        )

        conn.close()

        return jsonify({
            "status": "success",
            "message_id": message_id,

            # IMPORTANT
            "message": message if message else "",

            "file": filename,
            "file_type": file_type
        })

    except Exception as e:

        print("SEND MESSAGE ERROR:", str(e))

        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


# ================= START CONVERSATION =================

@app.route('/start_conversation', methods=['POST'])
def start_conversation():

    data = request.get_json()

    receiver_id = data.get('receiver_id')
    receiver_type = data.get('receiver_type')

    parent_id = session.get('parent_id')
    user_id = session.get('user_id')

    # ================= CHECK LOGIN =================

    if not parent_id and not user_id:

        return jsonify({
            "status": "error",
            "message": "Utilisateur non connecté"
        })

    # =========================================================
    # PARENT CONNECTÉ
    # =========================================================

    if parent_id:

        # ===== PARENT → ADMIN =====
        if receiver_type == "admin":

            conversation_id = get_or_create_conversation(
                parent_id=parent_id,
                user_id=receiver_id
            )

        # ===== PARENT → PARENT =====
        else:

            conversation_id = get_or_create_conversation(
                parent_id=parent_id,
                other_parent_id=receiver_id
            )

    # =========================================================
    # ADMIN CONNECTÉ
    # =========================================================

    else:

        # ===== ADMIN → PARENT =====
        conversation_id = get_or_create_conversation(
            parent_id=receiver_id,
            user_id=user_id
        )

    return jsonify({
        "status": "success",
        "conversation_id": conversation_id
    })



@app.route('/search_users')
def search_users():

    keyword = request.args.get('keyword', '').strip()

    conn = connect_db()
    cur = conn.cursor(dictionary=True)

    users = []

    # ================= RECHERCHE PARENTS =================
	
    sql_parents = """
        SELECT
            id,
            nom,
            prenom
        FROM parents
        WHERE nom LIKE %s
        OR prenom LIKE %s
        ORDER BY nom ASC
        LIMIT 20
    """

    search = "%" + keyword + "%"

    cur.execute(sql_parents, (search, search))

    parents = cur.fetchall()

    for p in parents:

        users.append({

            "id": p['id'],
            "nom": f"{p['nom']} {p['prenom']}",
            "type": "parent",
            "online": False

        })

    # ================= RECHERCHE ADMINS =================

    sql_admins = """
        SELECT
            id,
            nom
        FROM users
        WHERE nom LIKE %s
        ORDER BY nom ASC
        LIMIT 20
    """

    cur.execute(sql_admins, (search,))

    admins = cur.fetchall()

    for admin in admins:

        users.append({

            "id": admin['id'],
            "nom": admin['nom'],
            "type": "admin",
            "online": True

        })

    conn.close()

    return jsonify({
        "users": users
    })



# ================= MARK SEEN =================

@app.route('/mark_seen', methods=['POST'])
def mark_seen():

    try:

        conversation_id = request.form.get("conversation_id")

        if not conversation_id:

            return jsonify({
                "status": "error",
                "message": "Conversation invalide"
            }), 400

        user_id = session.get("user_id")
        parent_id = session.get("parent_id")

        conn = connect_db()
        cur = conn.cursor(dictionary=True)

        # ==================================================
        # GET MESSAGES
        # ==================================================

        cur.execute("""
            SELECT id
            FROM messages
            WHERE conversation_id = %s
        """, (conversation_id,))

        messages = cur.fetchall()

        # ==================================================
        # INSERT SEEN STATUS
        # ==================================================

        for msg in messages:

            message_id = msg['id']

            # Éviter les doublons

            cur.execute("""
                SELECT id
                FROM message_seen
                WHERE message_id = %s
                AND user_id <=> %s
                AND parent_id <=> %s
            """, (

                message_id,
                user_id,
                parent_id
            ))

            already_seen = cur.fetchone()

            if not already_seen:

                cur.execute("""
                    INSERT INTO message_seen(
                        message_id,
                        user_id,
                        parent_id
                    )

                    VALUES(%s, %s, %s)
                """, (

                    message_id,
                    user_id,
                    parent_id
                ))

        # ==================================================
        # UPDATE MAIN MESSAGE TABLE
        # ==================================================

        if parent_id:

            cur.execute("""
                UPDATE messages
                SET
                    is_seen = 1,
                    seen_at = NOW()
                WHERE conversation_id = %s
                AND sender_parent_id IS NULL
            """, (conversation_id,))

        elif user_id:

            cur.execute("""
                UPDATE messages
                SET
                    is_seen = 1,
                    seen_at = NOW()
                WHERE conversation_id = %s
                AND sender_user_id IS NULL
            """, (conversation_id,))

        conn.commit()

        # ==================================================
        # REALTIME EVENT
        # ==================================================

        socketio.emit(

            "messages_seen",

            {
                "conversation_id": int(conversation_id),
                "seen": True
            },

            room=f"conversation_{conversation_id}"
        )

        conn.close()

        return jsonify({
            "status": "success"
        })

    except Exception as e:

        print("MARK SEEN ERROR:", str(e))

        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500




@app.route('/react_message', methods=['POST'])
def react_message():

    message_id = request.form.get("message_id")
    emoji = request.form.get("emoji")

    user_id = session.get("user_id")
    parent_id = session.get("parent_id")

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO message_reactions(message_id, user_id, parent_id, emoji)
        VALUES(%s,%s,%s,%s)
    """, (message_id, user_id, parent_id, emoji))

    conn.commit()
    conn.close()

    socketio.emit("new_reaction", {
        "message_id": message_id,
        "emoji": emoji
    }, broadcast=True)

    return jsonify({"status": "ok"})

@app.route('/delete_message', methods=['POST'])
def delete_message():

    message_id = request.form.get("message_id")

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        UPDATE messages
        SET is_deleted = 1
        WHERE id = %s
    """, (message_id,))

    conn.commit()
    conn.close()

    socketio.emit("message_deleted", {
        "message_id": message_id
    }, broadcast=True)

    return jsonify({"status": "ok"})


@app.route('/edit_message', methods=['POST'])
def edit_message():

    message_id = request.form.get("message_id")
    new_message = request.form.get("message")

    conn = connect_db()
    cur = conn.cursor()

    cur.execute("""
        UPDATE messages
        SET message = %s, edited = 1
        WHERE id = %s
    """, (new_message, message_id))

    conn.commit()
    conn.close()

    socketio.emit("message_edited", {
        "message_id": message_id,
        "new_message": new_message
    }, broadcast=True)

    return jsonify({"status": "ok"})




# @app.route('/edit_message',
# methods=['POST'])
# def edit_message():


#     data=request.json


#     conn=connect_db()

#     cur=conn.cursor()


#     cur.execute("""
#     UPDATE messages

#     SET message=%s,
#     edited=1

#     WHERE id=%s

#     """,

#     (
#         data['message'],
#         data['id']
#     ))


#     conn.commit()


#     return jsonify(
#     {
#     "status":"success"
#     })







# @app.route('/delete_message',
# methods=['POST'])
# def delete_message():


#     data=request.json


#     conn=connect_db()

#     cur=conn.cursor()


#     cur.execute("""
#     UPDATE messages

#     SET is_deleted=1

#     WHERE id=%s

#     """,

#     (
#         data['id'],
#     ))


#     conn.commit()


#     return jsonify(
#     {
#     "status":"success"
#     })




# @app.route('/react_message',
# methods=['POST'])
# def react_message():


#     data=request.json


#     conn=connect_db()

#     cur=conn.cursor()


#     cur.execute("""
#     INSERT INTO message_reactions

#     (
#     message_id,
#     user_id,
#     reaction
#     )

#     VALUES(%s,%s,%s)

#     """,

#     (
#     data['message_id'],
#     session.get('user_id'),
#     data['reaction']
#     ))


#     conn.commit()


#     return jsonify(
#     {
#     "status":"success"
#     })



# ----------------------- RUN ------------------------

if __name__ == '__main__':
    socketio.run(app, debug=True)


