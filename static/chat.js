/*==========================================================
=
=           CHAPITRE 1 : VARIABLES GLOBALES
=
==========================================================*/

//----------------------------------------------------------
// Socket.IO
//----------------------------------------------------------

const socket = io();


//----------------------------------------------------------
// Conversation courante
//----------------------------------------------------------

let currentConversation = null;
let currentRoom = null;
let currentUserId = null;
let currentUserType = null;
let currentUserName = "";


//----------------------------------------------------------
// Messages
//----------------------------------------------------------

let messagesLoaded = false;


//----------------------------------------------------------
// Fichiers
//----------------------------------------------------------

let selectedFile = null;


//----------------------------------------------------------
// Audio
//----------------------------------------------------------

let mediaRecorder = null;
let audioChunks = [];
let isRecording = false;


//----------------------------------------------------------
// Recherche
//----------------------------------------------------------

let searchTimeout = null;


/*=========================================================
=
=                VARIABLES FICHIERS
=
=========================================================*/


let selectedFile = null;

let fileType = null;


//----------------------------------------------------------
// Eléments du DOM
//----------------------------------------------------------

const conversationList = document.getElementById("conversation-list");

const chatMessages = document.getElementById("chat-messages");

const messageInput = document.getElementById("message-input");

const sendButton = document.getElementById("send-message");

const fileInput = document.getElementById("message-file");

const filePreview = document.getElementById("file-preview");

const searchInput = document.getElementById("searchUser");

const searchResults = document.getElementById("search-results");

const emojiBtn = document.getElementById("emojiBtn");

const emojiPanel = document.getElementById("emojiPanel");

const recordBtn = document.getElementById("recordBtn");

const chatUserName = document.getElementById("chat-user-name");

const chatUserStatus = document.getElementById("chat-user-status");

const popupNotification = document.getElementById("popup-notification");

const popupMessage = document.getElementById("popup-message");

const notificationSound = document.getElementById("notifSound");


//----------------------------------------------------------
// URLs du Backend
//----------------------------------------------------------

const URL_LOAD_MESSAGES = "/load_messages";

const URL_SEND_MESSAGE = "/send_message";

const URL_EDIT_MESSAGE = "/edit_message";

const URL_DELETE_MESSAGE = "/delete_message";

const URL_MARK_SEEN = "/mark_seen";

const URL_SEARCH_USERS = "/search_users";

const URL_CREATE_CONVERSATION = "/create_conversation";


//----------------------------------------------------------
// Constantes
//----------------------------------------------------------

const IMAGE_TYPES = [
    "jpg",
    "jpeg",
    "png",
    "gif",
    "webp"
];

const DOCUMENT_TYPES = [
    "pdf",
    "doc",
    "docx",
    "xls",
    "xlsx",
    "txt",
    "zip",
    "rar"
];

const VIDEO_TYPES = [
    "mp4",
    "avi",
    "mov",
    "mkv"
];

const AUDIO_TYPES = [
    "mp3",
    "wav",
    "ogg",
    "webm",
    "m4a"
];





/*==========================================================
=
=           CHAPITRE 2 : UTILITAIRES
=
==========================================================*/


//==========================================================
// Empêcher les injections HTML
//==========================================================

function escapeHtml(text) {

    if (text === null || text === undefined) {
        return "";
    }

    return text
        .toString()
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}



//==========================================================
// Descendre automatiquement en bas du chat
//==========================================================

function scrollBottom() {

    if (!chatMessages) return;

    setTimeout(() => {

        chatMessages.scrollTop = chatMessages.scrollHeight;

    }, 50);

}



//==========================================================
// Afficher une erreur
//==========================================================

function showError(message) {

    alert(message);

}



//==========================================================
// Notification Popup
//==========================================================

function showPopup(title, message) {

    if (!popupNotification) return;

    const header = popupNotification.querySelector(".popup-header");

    if (header) {
        header.innerHTML = "🔔 " + title;
    }

    popupMessage.innerHTML = escapeHtml(message);

    popupNotification.style.display = "block";

    setTimeout(function () {

        popupNotification.style.display = "none";

    }, 4000);

}



//==========================================================
// Jouer le son de notification
//==========================================================

function playNotificationSound() {

    if (!notificationSound) return;

    notificationSound.currentTime = 0;

    notificationSound.play().catch(function () {

    });

}



//==========================================================
// Formater l'heure
//==========================================================

function formatTime(date) {

    const d = new Date(date);

    return d.toLocaleTimeString([], {

        hour: "2-digit",

        minute: "2-digit"

    });

}



//==========================================================
// Formater la date
//==========================================================

function formatDate(date) {

    const d = new Date(date);

    return d.toLocaleDateString();

}



//==========================================================
// Vérifier si un objet est vide
//==========================================================

function isEmpty(value) {

    return value === null ||
        value === undefined ||
        value === "";

}



//==========================================================
// Générer le nom d'une room Socket.IO
//==========================================================

function getRoomName(conversationId) {

    return "conversation_" + conversationId;

}



//==========================================================
// Vérifier le type d'un fichier
//==========================================================

function getExtension(filename) {

    if (!filename) return "";

    return filename.split(".").pop().toLowerCase();

}



//==========================================================
// Déterminer si le fichier est une image
//==========================================================

function isImage(filename) {

    return IMAGE_TYPES.includes(getExtension(filename));

}



//==========================================================
// Déterminer si le fichier est un document
//==========================================================

function isDocument(filename) {

    return DOCUMENT_TYPES.includes(getExtension(filename));

}



//==========================================================
// Déterminer si le fichier est une vidéo
//==========================================================

function isVideo(filename) {

    return VIDEO_TYPES.includes(getExtension(filename));

}



//==========================================================
// Déterminer si le fichier est un audio
//==========================================================

function isAudio(filename) {

    return AUDIO_TYPES.includes(getExtension(filename));

}



//==========================================================
// Vider la zone de saisie
//==========================================================

function clearInput() {

    messageInput.value = "";

    selectedFile = null;

    if (fileInput) {

        fileInput.value = "";

    }

    if (filePreview) {

        filePreview.innerHTML = "";

    }

}



//==========================================================
// Activer / Désactiver le bouton Envoyer
//==========================================================

function toggleSendButton() {

    if (!sendButton) return;

    const hasMessage = messageInput.value.trim().length > 0;

    const hasFile = selectedFile !== null;

    sendButton.disabled = !(hasMessage || hasFile);

}



//==========================================================
// Mettre à jour le titre du chat
//==========================================================

function updateChatHeader(name, status) {

    if (chatUserName) {

        chatUserName.textContent = name;

    }

    if (chatUserStatus) {

        chatUserStatus.textContent = status;

    }

}






/*==========================================================
=
=           CHAPITRE 3 : CONVERSATIONS
=
==========================================================*/


//==========================================================
// Ouvrir une conversation
//==========================================================

async function openConversation(item) {

    if (!item) return;

    // Retirer la sélection précédente
    document.querySelectorAll(".conversation-item").forEach(function (el) {
        el.classList.remove("active");
    });

    // Sélectionner la conversation
    item.classList.add("active");

    // Récupération des informations
    currentConversation = item.dataset.conversation;
    currentUserId = item.dataset.user;
    currentUserType = item.dataset.type;
    currentUserName = item.dataset.name;

    // Mise à jour de l'entête
    updateChatHeader(currentUserName, "Chargement...");

    // Suppression du badge non lu
    const badge = item.querySelector(".unread-badge");

    if (badge) {
        badge.classList.add("d-none");
        badge.innerHTML = "";
    }

    // Quitter l'ancienne room
    if (currentRoom) {
        socket.emit("leave_room", {
            room: currentRoom
        });
    }

    // Nouvelle room
    currentRoom = getRoomName(currentConversation);

    socket.emit("join_room", {
        room: currentRoom
    });

    // Charger les messages
    await loadMessages(currentConversation);

    // Marquer comme lus
    markConversationAsSeen(currentConversation);

    // Scroll
    scrollBottom();

}



//==========================================================
// Charger automatiquement la première conversation
//==========================================================

function loadConversation() {

    const first = document.querySelector(".conversation-item");

    if (first) {

        openConversation(first);

    }

}



//==========================================================
// Créer une nouvelle conversation
//==========================================================

async function createConversation(userId, userType) {

    try {

        const response = await fetch(URL_CREATE_CONVERSATION, {

            method: "POST",

            headers: {

                "Content-Type": "application/json"

            },

            body: JSON.stringify({

                user_id: userId,

                user_type: userType

            })

        });

        const data = await response.json();

        if (data.status !== "success") {

            showError(data.message);

            return;

        }

        location.reload();

    }

    catch (error) {

        console.error(error);

        showError("Impossible de créer la conversation.");

    }

}



//==========================================================
// Marquer la conversation comme lue
//==========================================================

async function markConversationAsSeen(conversationId) {

    if (!conversationId) return;

    try {

        await fetch(URL_MARK_SEEN, {

            method: "POST",

            headers: {

                "Content-Type": "application/json"

            },

            body: JSON.stringify({

                conversation_id: conversationId

            })

        });

    }

    catch (error) {

        console.log(error);

    }

}



//==========================================================
// Mettre à jour le dernier message de la liste
//==========================================================

function updateConversationPreview(conversationId, text, time) {

    const item = document.querySelector(
        '.conversation-item[data-conversation="' +
        conversationId +
        '"]'
    );

    if (!item) return;

    const lastMessage = item.querySelector(".last-message");

    if (lastMessage) {

        lastMessage.textContent = text;

    }

    const small = item.querySelector("small.text-muted");

    if (small) {

        small.textContent = time;

    }

}



//==========================================================
// Déplacer la conversation en haut de la liste
//==========================================================

function moveConversationToTop(conversationId) {

    const item = document.querySelector(
        '.conversation-item[data-conversation="' +
        conversationId +
        '"]'
    );

    if (!item) return;

    conversationList.prepend(item);

}



//==========================================================
// Ajouter un badge de message non lu
//==========================================================

function increaseUnreadBadge(conversationId) {

    const item = document.querySelector(
        '.conversation-item[data-conversation="' +
        conversationId +
        '"]'
    );

    if (!item) return;

    const badge = item.querySelector(".unread-badge");

    if (!badge) return;

    let total = parseInt(badge.textContent);

    if (isNaN(total)) {

        total = 0;

    }

    total++;

    badge.textContent = total;

    badge.classList.remove("d-none");

}



//==========================================================
// Gestion des clics sur les conversations
//==========================================================

document.addEventListener("click", function (e) {

    const item = e.target.closest(".open-conversation");

    if (!item) return;

    openConversation(item);

});






/*==========================================================
=
=           4.1 RENDER MESSAGE
=
==========================================================*/

function renderMessage(msg) {

    //------------------------------------------------------
    // Message principal
    //------------------------------------------------------

    const message = document.createElement("div");

    message.className =
        "message " + (msg.mine ? "mine" : "other");

    message.dataset.id = msg.id;


    //------------------------------------------------------
    // Bulle
    //------------------------------------------------------

    const content = document.createElement("div");

    content.className = "message-content";

    message.appendChild(content);


    //------------------------------------------------------
    // Message supprimé
    //------------------------------------------------------

    if (msg.is_deleted) {

        const deleted = document.createElement("i");

        deleted.className = "text-muted";

        deleted.textContent =
            "Ce message a été supprimé.";

        content.appendChild(deleted);

    }

    else {

        //--------------------------------------------------
        // Texte
        //--------------------------------------------------

        if (msg.message && msg.message.trim() !== "") {

            const text = document.createElement("div");

            text.className = "message-text";

            text.textContent = msg.message;

            content.appendChild(text);

        }


        //--------------------------------------------------
        // IMAGE
        //--------------------------------------------------

        if (msg.file_type === "image" && msg.file_url) {

            const link = document.createElement("a");

            link.href = msg.file_url;

            link.target = "_blank";

            const img = document.createElement("img");

            img.src = msg.file_url;

            img.className = "chat-image img-fluid";

            img.loading = "lazy";

            link.appendChild(img);

            content.appendChild(link);

        }


        //--------------------------------------------------
        // AUDIO
        //--------------------------------------------------

        else if (
            msg.file_type === "audio"
            &&
            msg.file_url
        ) {

            const audio =
                document.createElement("audio");

            audio.controls = true;

            audio.src = msg.file_url;

            content.appendChild(audio);

        }


        //--------------------------------------------------
        // VIDEO
        //--------------------------------------------------

        else if (
            msg.file_type === "video"
            &&
            msg.file_url
        ) {

            const video =
                document.createElement("video");

            video.controls = true;

            video.src = msg.file_url;

            video.style.maxWidth = "240px";

            video.style.borderRadius = "10px";

            content.appendChild(video);

        }


        //--------------------------------------------------
        // DOCUMENT
        //--------------------------------------------------

        else if (

            (
                msg.file_type === "document"
                ||
                msg.file_type === "file"
            )

            &&

            msg.file_url

        ) {

            const file =
                document.createElement("a");

            file.href = msg.file_url;

            file.target = "_blank";

            file.className = "file-link";

            file.textContent =
                "📄 Télécharger le fichier";

            content.appendChild(file);

        }


        //--------------------------------------------------
        // Boutons Modifier/Supprimer
        //--------------------------------------------------

        if (msg.mine) {

            const actions =
                document.createElement("div");

            actions.className = "actions";


            const edit =
                document.createElement("button");

            edit.className = "edit-message";

            edit.dataset.id = msg.id;

            edit.innerHTML = "✏️";


            const del =
                document.createElement("button");

            del.className = "delete-message";

            del.dataset.id = msg.id;

            del.innerHTML = "🗑️";


            actions.appendChild(edit);

            actions.appendChild(del);

            content.appendChild(actions);

        }

    }


    //------------------------------------------------------
    // Heure
    //------------------------------------------------------

    const time =
        document.createElement("div");

    time.className = "message-time";

    time.textContent = msg.time || "";


    //------------------------------------------------------
    // Vu / Envoyé
    //------------------------------------------------------

    if (msg.mine) {

        const seen =
            document.createElement("span");

        seen.className = "seen-status";

        if (msg.seen) {

            seen.innerHTML = " ✔✔";

        }

        else if (msg.delivered) {

            seen.innerHTML = " ✔";

        }

        time.appendChild(seen);

    }


    //------------------------------------------------------
    // Modifié
    //------------------------------------------------------

    if (msg.edited) {

        const edited =
            document.createElement("small");

        edited.className =
            "text-muted ms-1";

        edited.textContent =
            "(modifié)";

        time.appendChild(edited);

    }


    content.appendChild(time);


    //------------------------------------------------------
    // Retour
    //------------------------------------------------------

    return message;

}






/*=========================================================
=
=                CHAPITRE 4.2
=             ENVOI DES MESSAGES
=
=========================================================*/

/*
---------------------------------------------------------
Construction d'un FormData
---------------------------------------------------------
*/
function buildMessageFormData() {

    const formData = new FormData();

    formData.append(
        "conversation_id",
        currentConversationId
    );

    formData.append(
        "message",
        messageInput.value.trim()
    );

    if (selectedFile) {
        formData.append(
            "file",
            selectedFile
        );
    }

    return formData;

}


/*
---------------------------------------------------------
Réinitialiser la zone d'écriture
---------------------------------------------------------
*/
function clearMessageBox() {

    messageInput.value = "";

    selectedFile = null;

    if (fileInput) {
        fileInput.value = "";
    }

    if (filePreview) {
        filePreview.innerHTML = "";
    }

}


/*
---------------------------------------------------------
Activation / Désactivation du bouton
---------------------------------------------------------
*/
function toggleSendButton(disabled) {

    if (!sendButton) return;

    sendButton.disabled = disabled;

    if (disabled) {

        sendButton.innerHTML =
            '<span class="spinner-border spinner-border-sm"></span>';

    } else {

        sendButton.innerHTML = "Envoyer";

    }

}


/*
---------------------------------------------------------
Envoyer un message
---------------------------------------------------------
*/
async function sendMessage() {

    if (!currentConversationId) {

        showError("Sélectionnez une conversation.");

        return;

    }

    const text = messageInput.value.trim();

    if (text === "" && !selectedFile) {

        return;

    }

    try {

        toggleSendButton(true);

        const response = await fetch(
            "/send_message",
            {
                method: "POST",
                body: buildMessageFormData()
            }
        );

        const data = await response.json();

        if (data.status !== "success") {

            showError(data.message);

            toggleSendButton(false);

            return;

        }

        clearMessageBox();

        toggleSendButton(false);

    }

    catch (err) {

        console.error(err);

        showError("Impossible d'envoyer le message.");

        toggleSendButton(false);

    }

}


/*
---------------------------------------------------------
Envoyer avec la touche Entrée
---------------------------------------------------------
*/
function handleEnterKey(e) {

    if (e.key !== "Enter") return;

    if (e.shiftKey) return;

    e.preventDefault();

    sendMessage();

}


/*
---------------------------------------------------------
Afficher immédiatement un message local
(optimiste si nécessaire)
---------------------------------------------------------
*/
function appendLocalMessage(message) {

    renderMessage(message);

    scrollBottom();

}


/*
---------------------------------------------------------
Mettre à jour le dernier message
dans la liste des conversations
---------------------------------------------------------
*/
function updateConversationPreview(message) {

    const item = document.querySelector(
        `.conversation-item[data-conversation="${message.conversation_id}"]`
    );

    if (!item) return;

    const preview = item.querySelector(".last-message");

    if (preview) {

        if (message.message !== "") {

            preview.textContent = message.message;

        } else {

            switch (message.file_type) {

                case "image":
                    preview.textContent = "📷 Image";
                    break;

                case "audio":
                    preview.textContent = "🎤 Audio";
                    break;

                case "video":
                    preview.textContent = "🎥 Vidéo";
                    break;

                case "document":
                    preview.textContent = "📄 Document";
                    break;

                default:
                    preview.textContent = "📎 Fichier";

            }

        }

    }

}


/*
---------------------------------------------------------
Envoyer automatiquement après sélection
d'un fichier (optionnel)
---------------------------------------------------------
*/
function autoSendFile() {

    if (!selectedFile) return;

    sendMessage();

}







/*=========================================================
=
=                 CHAPITRE 5
=             GESTION DES FICHIERS
=
=========================================================*/

/*
===========================================================
VARIABLES
===========================================================
*/

let selectedFile = null;
let fileType = null;


/*
===========================================================
DETECTION DU TYPE DE FICHIER
===========================================================
*/

function detectFileType(file) {

    const extension = file.name
        .split(".")
        .pop()
        .toLowerCase();

    if ([
        "jpg",
        "jpeg",
        "png",
        "gif",
        "webp"
    ].includes(extension)) {

        return "image";

    }

    if ([
        "mp4",
        "avi",
        "mov",
        "mkv"
    ].includes(extension)) {

        return "video";

    }

    if ([
        "mp3",
        "wav",
        "ogg",
        "webm",
        "m4a"
    ].includes(extension)) {

        return "audio";

    }

    if ([
        "pdf",
        "doc",
        "docx",
        "xls",
        "xlsx",
        "txt",
        "zip",
        "rar"
    ].includes(extension)) {

        return "document";

    }

    return "file";

}


/*
===========================================================
SELECTION D'UN FICHIER
===========================================================
*/

function previewFile(event) {

    const file = event.target.files[0];

    if (!file) {

        return;

    }

    selectedFile = file;

    fileType = detectFileType(file);

    displayPreview(file, fileType);

}


/*
===========================================================
AFFICHAGE DE L'APERÇU
===========================================================
*/

function displayPreview(file, type) {

    if (!filePreview) {

        return;

    }

    filePreview.innerHTML = "";

    let html = "";

    if (type === "image") {

        const url = URL.createObjectURL(file);

        html = `

        <div class="preview-container">

            <img
                src="${url}"
                class="preview-image">

            <div class="preview-name">

                ${file.name}

            </div>

            <button
                type="button"
                onclick="removeSelectedFile()">

                ❌

            </button>

        </div>

        `;

    }

    else if (type === "audio") {

        const url = URL.createObjectURL(file);

        html = `

        <audio controls>

            <source src="${url}">

        </audio>

        <div class="preview-name">

            🎤 ${file.name}

        </div>

        <button
            type="button"
            onclick="removeSelectedFile()">

            ❌

        </button>

        `;

    }

    else if (type === "video") {

        const url = URL.createObjectURL(file);

        html = `

        <video
            controls
            width="220">

            <source src="${url}">

        </video>

        <div class="preview-name">

            🎥 ${file.name}

        </div>

        <button
            type="button"
            onclick="removeSelectedFile()">

            ❌

        </button>

        `;

    }

    else {

        html = `

        <div class="preview-file">

            📎 ${file.name}

            <br>

            <small>

                ${formatFileSize(file.size)}

            </small>

            <br>

            <button
                type="button"
                onclick="removeSelectedFile()">

                ❌

            </button>

        </div>

        `;

    }

    filePreview.innerHTML = html;

}


/*
===========================================================
SUPPRIMER LE FICHIER SELECTIONNE
===========================================================
*/

function removeSelectedFile() {

    selectedFile = null;

    fileType = null;

    if (fileInput) {

        fileInput.value = "";

    }

    if (filePreview) {

        filePreview.innerHTML = "";

    }

}


/*
===========================================================
TAILLE DU FICHIER
===========================================================
*/

function formatFileSize(bytes) {

    if (bytes === 0) {

        return "0 Byte";

    }

    const sizes = [

        "Bytes",
        "KB",
        "MB",
        "GB"

    ];

    const i = Math.floor(

        Math.log(bytes) /
        Math.log(1024)

    );

    return (

        Math.round(
            bytes /
            Math.pow(1024, i)
        )

        +

        " "

        +

        sizes[i]

    );

}


/*
===========================================================
INITIALISATION DES FICHIERS
===========================================================
*/

if (fileInput) {

    fileInput.addEventListener(

        "change",

        previewFile

    );

}







/*=========================================================
=
=                 CHAPITRE 6
=              SOCKET.IO (Partie 1/3)
=
=========================================================*/


/*
===========================================================
VARIABLES SOCKET.IO
===========================================================
*/

const socket = io();

let currentRoom = null;

let socketConnected = false;


/*
===========================================================
CONNEXION AU SERVEUR
===========================================================
*/

socket.on("connect", function () {

    console.log("Socket connecté");

    socketConnected = true;

    if (currentConversationId) {

        joinRoom(currentConversationId);

    }

});


/*
===========================================================
DECONNEXION
===========================================================
*/

socket.on("disconnect", function () {

    console.log("Socket déconnecté");

    socketConnected = false;

});


/*
===========================================================
RECONNEXION
===========================================================
*/

socket.on("reconnect", function () {

    console.log("Socket reconnecté");

    socketConnected = true;

    if (currentConversationId) {

        joinRoom(currentConversationId);

    }

});


/*
===========================================================
ERREUR SOCKET
===========================================================
*/

socket.on("connect_error", function (error) {

    console.error("Erreur Socket :", error);

});


/*
===========================================================
REJOINDRE UNE CONVERSATION
===========================================================
*/

function joinRoom(conversationId) {

    if (!socketConnected) {

        return;

    }

    if (!conversationId) {

        return;

    }

    const room = "conversation_" + conversationId;


    /*
    ----------------------------------------
    Quitter l'ancienne room
    ----------------------------------------
    */

    if (currentRoom && currentRoom !== room) {

        leaveRoom();

    }


    /*
    ----------------------------------------
    Entrer dans la nouvelle room
    ----------------------------------------
    */

    socket.emit("join", {

        room: room

    });

    currentRoom = room;

    console.log("Room join :", room);

}


/*
===========================================================
QUITTER UNE ROOM
===========================================================
*/

function leaveRoom() {

    if (!currentRoom) {

        return;

    }

    socket.emit("leave", {

        room: currentRoom

    });

    console.log("Room leave :", currentRoom);

    currentRoom = null;

}


/*
===========================================================
CHANGEMENT DE CONVERSATION
===========================================================
*/

function switchConversation(conversationId) {

    if (conversationId == currentConversationId) {

        return;

    }

    currentConversationId = conversationId;

    joinRoom(conversationId);

    loadMessages(conversationId);

}


/*
===========================================================
VERIFIER SI UNE ROOM EST ACTIVE
===========================================================
*/

function isCurrentRoom(conversationId) {

    return currentRoom ===
        "conversation_" + conversationId;

}


/*
===========================================================
EMISSION D'UN EVENEMENT PERSONNALISE
===========================================================
*/

function emitSocket(eventName, data = {}) {

    if (!socketConnected) {

        return;

    }

    socket.emit(eventName, data);

}


/*
===========================================================
PING SERVEUR
===========================================================
*/

setInterval(function () {

    if (socketConnected) {

        socket.emit("ping_server");

    }

}, 30000);






/*=========================================================
=
=          CHAPITRE 6 - SOCKET.IO
=               PARTIE 2/3
=
=========================================================*/


/*
===========================================================
RECEPTION D'UN NOUVEAU MESSAGE
===========================================================
*/

socket.on("new_message", function (msg) {

    console.log("Nouveau message :", msg);

    /*
    ---------------------------------------
    Mise à jour de la conversation
    ---------------------------------------
    */

    updateConversationPreview(msg);

    moveConversationToTop(msg.conversation_id);

    /*
    ---------------------------------------
    Conversation actuellement ouverte
    ---------------------------------------
    */

    if (parseInt(currentConversationId) === parseInt(msg.conversation_id)) {

        const element = renderMessage(msg);

        chatMessages.appendChild(element);

        scrollBottom();

        markConversationAsRead(msg.conversation_id);

        return;

    }

    /*
    ---------------------------------------
    Sinon :
    Badge + notification
    ---------------------------------------
    */

    incrementUnreadBadge(msg.conversation_id);

    showPopupNotification(msg);

    playNotificationSound();

});



/*
===========================================================
DEPLACER UNE CONVERSATION EN HAUT
===========================================================
*/

function moveConversationToTop(conversationId) {

    const item = document.querySelector(

        `.conversation-item[data-conversation="${conversationId}"]`

    );

    if (!item) {

        return;

    }

    conversationList.prepend(item);

}



/*
===========================================================
INCREMENTER LE BADGE
===========================================================
*/

function incrementUnreadBadge(conversationId) {

    const item = document.querySelector(

        `.conversation-item[data-conversation="${conversationId}"]`

    );

    if (!item) {

        return;

    }

    const badge = item.querySelector(".unread-badge");

    if (!badge) {

        return;

    }

    let total = parseInt(badge.textContent);

    if (isNaN(total)) {

        total = 0;

    }

    total++;

    badge.textContent = total;

    badge.classList.remove("d-none");

}



/*
===========================================================
REINITIALISER LE BADGE
===========================================================
*/

function clearUnreadBadge(conversationId) {

    const item = document.querySelector(

        `.conversation-item[data-conversation="${conversationId}"]`

    );

    if (!item) {

        return;

    }

    const badge = item.querySelector(".unread-badge");

    if (!badge) {

        return;

    }

    badge.textContent = 0;

    badge.classList.add("d-none");

}



/*
===========================================================
NOTIFICATION POPUP
===========================================================
*/

function showPopupNotification(msg) {

    if (!popupNotification) {

        return;

    }

    let text = "";

    if (msg.message) {

        text = msg.sender_name + " : " + msg.message;

    }

    else {

        switch (msg.file_type) {

            case "image":

                text = msg.sender_name + " a envoyé une image.";

                break;

            case "audio":

                text = msg.sender_name + " a envoyé un audio.";

                break;

            case "video":

                text = msg.sender_name + " a envoyé une vidéo.";

                break;

            case "document":

                text = msg.sender_name + " a envoyé un document.";

                break;

            default:

                text = msg.sender_name + " a envoyé un fichier.";

        }

    }

    popupMessage.textContent = text;

    popupNotification.style.display = "block";

    setTimeout(function () {

        popupNotification.style.display = "none";

    }, 5000);

}



/*
===========================================================
SON DE NOTIFICATION
===========================================================
*/

function playNotificationSound() {

    if (!notificationSound) {

        return;

    }

    notificationSound.currentTime = 0;

    notificationSound.play().catch(function () { });

}



/*
===========================================================
MISE A JOUR DU DERNIER MESSAGE
===========================================================
*/

function updateConversationPreview(msg) {

    const item = document.querySelector(

        `.conversation-item[data-conversation="${msg.conversation_id}"]`

    );

    if (!item) {

        return;

    }

    const preview = item.querySelector(".last-message");

    if (!preview) {

        return;

    }

    if (msg.message) {

        preview.textContent = msg.message;

    }

    else {

        switch (msg.file_type) {

            case "image":

                preview.textContent = "📷 Image";

                break;

            case "audio":

                preview.textContent = "🎤 Audio";

                break;

            case "video":

                preview.textContent = "🎥 Vidéo";

                break;

            case "document":

                preview.textContent = "📄 Document";

                break;

            default:

                preview.textContent = "📎 Fichier";

        }

    }

}



/*
===========================================================
MARQUER UNE CONVERSATION COMME LUE
===========================================================
*/

function markConversationAsRead(conversationId) {

    clearUnreadBadge(conversationId);

    emitSocket("mark_seen", {

        conversation_id: conversationId

    });

}





/*=========================================================
=
=          CHAPITRE 6 - SOCKET.IO
=               PARTIE 3/3
=
=========================================================*/


/*
===========================================================
MESSAGE LIVRE
===========================================================
*/

socket.on("message_delivered", function (data) {

    updateMessageStatus(

        data.message_id,

        "delivered"

    );

});



/*
===========================================================
MESSAGE VU
===========================================================
*/

socket.on("message_seen", function (data) {

    updateMessageStatus(

        data.message_id,

        "seen"

    );

});



/*
===========================================================
MISE A JOUR DU STATUT
===========================================================
*/

function updateMessageStatus(messageId, status) {

    const message = document.querySelector(

        `.message[data-id="${messageId}"]`

    );

    if (!message) {

        return;

    }

    const icon = message.querySelector(

        ".seen-status"

    );

    if (!icon) {

        return;

    }

    switch (status) {

        case "sending":

            icon.innerHTML = "🕓";

            break;

        case "sent":

            icon.innerHTML = "✓";

            break;

        case "delivered":

            icon.innerHTML = "✓✓";

            break;

        case "seen":

            icon.innerHTML =

                '<span style="color:#4FC3F7;">✓✓</span>';

            break;

    }

}



/*
===========================================================
UTILISATEUR CONNECTE
===========================================================
*/

socket.on("user_online", function (data) {

    updateUserStatus(

        data.user_id,

        true

    );

});



/*
===========================================================
UTILISATEUR DECONNECTE
===========================================================
*/

socket.on("user_offline", function (data) {

    updateUserStatus(

        data.user_id,

        false

    );

});



/*
===========================================================
MISE A JOUR DU STATUT UTILISATEUR
===========================================================
*/

function updateUserStatus(userId, online) {

    const conversation = document.querySelector(

        `.conversation-item[data-user="${userId}"]`

    );

    if (!conversation) {

        return;

    }

    const status =

        conversation.querySelector(".user-status");

    if (!status) {

        return;

    }

    if (online) {

        status.innerHTML =

            '<span class="text-success">● En ligne</span>';

    }

    else {

        status.innerHTML =

            '<span class="text-muted">● Hors ligne</span>';

    }

}



/*
===========================================================
MESSAGE SUPPRIME
===========================================================
*/

socket.on("message_deleted", function (data) {

    const message = document.querySelector(

        `.message[data-id="${data.message_id}"]`

    );

    if (!message) {

        return;

    }

    const content =

        message.querySelector(".message-content");

    if (content) {

        content.innerHTML =

            "<i>Ce message a été supprimé.</i>";

    }

});



/*
===========================================================
MESSAGE MODIFIE
===========================================================
*/

socket.on("message_edited", function (data) {

    const message = document.querySelector(

        `.message[data-id="${data.message_id}"]`

    );

    if (!message) {

        return;

    }

    const text =

        message.querySelector(".message-text");

    if (text) {

        text.innerHTML =

            escapeHtml(data.message)

            +

            " <small>(modifié)</small>";

    }

});



/*
===========================================================
OUVERTURE AUTOMATIQUE DE LA ROOM
===========================================================
*/

function initializeSocket() {

    if (currentConversationId) {

        joinRoom(currentConversationId);

    }

}



/*
===========================================================
FERMETURE DE LA ROOM
===========================================================
*/

window.addEventListener(

    "beforeunload",

    function () {

        leaveRoom();

    }

);



/*
===========================================================
INITIALISATION SOCKET
===========================================================
*/

document.addEventListener(

    "DOMContentLoaded",

    function () {

        initializeSocket();

    }

);





/*=========================================================
=
=                 CHAPITRE 7
=              GESTION DES EMOJIS
=
=========================================================*/


/*
===========================================================
OUVRIR / FERMER LE PANNEAU
===========================================================
*/

function toggleEmojiPanel() {

    if (!emojiPanel) {

        return;

    }

    if (emojiPanel.style.display === "block") {

        emojiPanel.style.display = "none";

    }

    else {

        emojiPanel.style.display = "block";

    }

}


/*
===========================================================
FERMER LE PANNEAU
===========================================================
*/

function closeEmojiPanel() {

    if (!emojiPanel) {

        return;

    }

    emojiPanel.style.display = "none";

}


/*
===========================================================
INSERER UN EMOJI
===========================================================
*/

function insertEmoji(emoji) {

    if (!messageInput) {

        return;

    }

    const start = messageInput.selectionStart;

    const end = messageInput.selectionEnd;

    const text = messageInput.value;

    messageInput.value =

        text.substring(0, start)

        +

        emoji

        +

        text.substring(end);

    messageInput.focus();

    messageInput.selectionStart =

        messageInput.selectionEnd =

        start + emoji.length;

}


/*
===========================================================
INITIALISATION DES EMOJIS
===========================================================
*/

function initializeEmojis() {

    if (!emojiPanel) {

        return;

    }

    const emojis = emojiPanel.querySelectorAll("span");

    emojis.forEach(function (item) {

        item.style.cursor = "pointer";

        item.addEventListener("click", function () {

            insertEmoji(item.textContent);

        });

    });

}


/*
===========================================================
FERMETURE SI CLIC AILLEURS
===========================================================
*/

document.addEventListener("click", function (e) {

    if (!emojiPanel) {

        return;

    }

    if (

        e.target !== emojiBtn &&

        !emojiBtn.contains(e.target) &&

        !emojiPanel.contains(e.target)

    ) {

        closeEmojiPanel();

    }

});


/*
===========================================================
BOUTON EMOJI
===========================================================
*/

if (emojiBtn) {

    emojiBtn.addEventListener(

        "click",

        function (e) {

            e.stopPropagation();

            toggleEmojiPanel();

        }

    );

}


/*
===========================================================
RACCOURCI CLAVIER
CTRL + E
===========================================================
*/

document.addEventListener("keydown", function (e) {

    if (e.ctrlKey && e.key.toLowerCase() == "e") {

        e.preventDefault();

        toggleEmojiPanel();

    }

});


/*
===========================================================
FERMETURE PAR ECHAP
===========================================================
*/

document.addEventListener("keydown", function (e) {

    if (e.key === "Escape") {

        closeEmojiPanel();

    }

});


/*
===========================================================
POSITION DU CURSEUR
===========================================================
*/

messageInput.addEventListener("click", function () {

    this.dataset.cursor = this.selectionStart;

});


messageInput.addEventListener("keyup", function () {

    this.dataset.cursor = this.selectionStart;

});


/*
===========================================================
INITIALISATION
===========================================================
*/

initializeEmojis();






/*=========================================================
=
=                 CHAPITRE 8
=          ENREGISTREMENT AUDIO
=
=========================================================*/


/*
===========================================================
VARIABLES AUDIO
===========================================================
*/

let mediaRecorder = null;

let audioChunks = [];

let isRecording = false;

let recordedAudioBlob = null;


/*
===========================================================
DEMARRER L'ENREGISTREMENT
===========================================================
*/

async function startRecording() {

    try {

        const stream = await navigator.mediaDevices.getUserMedia({

            audio: true

        });

        audioChunks = [];

        mediaRecorder = new MediaRecorder(stream);

        mediaRecorder.start();

        isRecording = true;

        recordBtn.innerHTML = "⏹️";

        recordBtn.classList.add("btn-danger");

        mediaRecorder.ondataavailable = function (e) {

            if (e.data.size > 0) {

                audioChunks.push(e.data);

            }

        };

        mediaRecorder.onstop = function () {

            recordedAudioBlob = new Blob(

                audioChunks,

                {

                    type: "audio/webm"

                }

            );

            previewRecordedAudio();

            stream.getTracks().forEach(function (track) {

                track.stop();

            });

        };

    }

    catch (error) {

        console.error(error);

        showError(

            "Impossible d'accéder au microphone."

        );

    }

}



/*
===========================================================
ARRETER L'ENREGISTREMENT
===========================================================
*/

function stopRecording() {

    if (!mediaRecorder) {

        return;

    }

    mediaRecorder.stop();

    isRecording = false;

    recordBtn.innerHTML = "🎤";

    recordBtn.classList.remove("btn-danger");

}



/*
===========================================================
PREVISUALISATION AUDIO
===========================================================
*/

function previewRecordedAudio() {

    if (!recordedAudioBlob) {

        return;

    }

    const url = URL.createObjectURL(

        recordedAudioBlob

    );

    filePreview.innerHTML = `

        <div class="preview-file">

            <p>

                🎤 Message vocal prêt

            </p>

            <audio controls src="${url}"></audio>

            <br><br>

            <button

                class="btn btn-sm btn-danger"

                onclick="cancelRecordedAudio()">

                Supprimer

            </button>

        </div>

    `;

}



/*
===========================================================
SUPPRIMER L'AUDIO
===========================================================
*/

function cancelRecordedAudio() {

    recordedAudioBlob = null;

    filePreview.innerHTML = "";

}



/*
===========================================================
ENVOYER L'AUDIO
===========================================================
*/

async function sendRecordedAudio() {

    if (!recordedAudioBlob) {

        return;

    }

    const formData = new FormData();

    formData.append(

        "conversation_id",

        currentConversationId

    );

    formData.append(

        "message",

        ""

    );

    formData.append(

        "file",

        recordedAudioBlob,

        "audio.webm"

    );

    try {

        const response = await fetch(

            "/send_message",

            {

                method: "POST",

                body: formData

            }

        );

        const result = await response.json();

        if (result.status === "success") {

            cancelRecordedAudio();

        }

        else {

            showError(

                result.message

            );

        }

    }

    catch (error) {

        console.error(error);

        showError(

            "Erreur lors de l'envoi du message vocal."

        );

    }

}



/*
===========================================================
GESTION DU BOUTON MICROPHONE
===========================================================
*/

recordBtn.addEventListener(

    "click",

    function () {

        if (isRecording) {

            stopRecording();

        }

        else {

            startRecording();

        }

    }

);



/*
===========================================================
ENVOI AUTOMATIQUE SI CTRL+ENTREE
===========================================================
*/

document.addEventListener(

    "keydown",

    function (e) {

        if (

            e.ctrlKey &&

            e.key === "Enter"

        ) {

            if (recordedAudioBlob) {

                sendRecordedAudio();

            }

        }

    }

);



/*
===========================================================
FERMETURE DE LA PAGE
===========================================================
*/

window.addEventListener(

    "beforeunload",

    function () {

        if (

            mediaRecorder &&

            isRecording

        ) {

            mediaRecorder.stop();

        }

    }

);






/*=========================================================
=
=                 CHAPITRE 9
=        RECHERCHE DES UTILISATEURS
=
=========================================================*/


/*
===========================================================
VARIABLE TIMER
===========================================================
*/

let searchTimeout = null;


/*
===========================================================
VIDER LES RESULTATS
===========================================================
*/

function clearSearchResults() {

    if (!searchResults) {

        return;

    }

    searchResults.innerHTML = "";

    searchResults.style.display = "none";

}


/*
===========================================================
AFFICHER LES RESULTATS
===========================================================
*/

function displaySearchResults(users) {

    clearSearchResults();

    if (!users || users.length === 0) {

        return;

    }

    users.forEach(function (user) {

        const div = document.createElement("div");

        div.className = "search-user-item";

        div.innerHTML = `

            <div>

                <strong>${escapeHtml(user.nom)}</strong>

                <br>

                <small>${user.type}</small>

            </div>

        `;

        div.addEventListener("click", function () {

            createConversation(

                user.id,

                user.type

            );

            clearSearchResults();

            searchUser.value = "";

        });

        searchResults.appendChild(div);

    });

    searchResults.style.display = "block";

}


/*
===========================================================
RECHERCHE AJAX
===========================================================
*/

async function searchUsers(keyword) {

    if (keyword.length < 2) {

        clearSearchResults();

        return;

    }

    try {

        const response = await fetch(

            "/search_users?q=" +

            encodeURIComponent(keyword)

        );

        const users = await response.json();

        displaySearchResults(users);

    }

    catch (error) {

        console.error(error);

    }

}


/*
===========================================================
SAISIE DANS LE CHAMP
===========================================================
*/

searchUser.addEventListener(

    "keyup",

    function () {

        clearTimeout(searchTimeout);

        const value = this.value.trim();

        searchTimeout = setTimeout(function () {

            searchUsers(value);

        }, 300);

    }

);


/*
===========================================================
FERMETURE SI CLIC AILLEURS
===========================================================
*/

document.addEventListener(

    "click",

    function (e) {

        if (

            !searchResults.contains(e.target)

            &&

            e.target !== searchUser

        ) {

            clearSearchResults();

        }

    }

);


/*
===========================================================
TOUCHE ECHAP
===========================================================
*/

searchUser.addEventListener(

    "keydown",

    function (e) {

        if (e.key === "Escape") {

            clearSearchResults();

        }

    }

);


/*
===========================================================
TOUCHE ENTREE
===========================================================
*/

searchUser.addEventListener(

    "keydown",

    function (e) {

        if (

            e.key === "Enter"

        ) {

            e.preventDefault();

            const first =

                searchResults.querySelector(

                    ".search-user-item"

                );

            if (first) {

                first.click();

            }

        }

    }

);


/*
===========================================================
RECHARGEMENT DES CONVERSATIONS
===========================================================
*/

function refreshConversationList() {

    loadConversations();

}


/*
===========================================================
CREATION TERMINEE
===========================================================
*/

async function createConversation(

    userId,

    userType

) {

    try {

        const response = await fetch(

            "/create_conversation",

            {

                method: "POST",

                headers: {

                    "Content-Type":

                        "application/json"

                },

                body: JSON.stringify({

                    other_id: userId,

                    other_type: userType

                })

            }

        );

        const result = await response.json();

        if (result.status === "success") {

            refreshConversationList();

            openConversation(

                result.conversation_id,

                userId,

                userType,

                result.name

            );

        }

        else {

            showError(result.message);

        }

    }

    catch (error) {

        console.error(error);

        showError(

            "Impossible de créer la conversation."

        );

    }

}





/*=========================================================
=
=                 CHAPITRE 10
=           INITIALISATION GENERALE
=
=========================================================*/


/*
===========================================================
INITIALISER LES EVENEMENTS
===========================================================
*/

function initializeEvents() {

    /*
    ===============================
    BOUTON ENVOYER
    ===============================
    */

    if (sendButton) {

        sendButton.addEventListener(

            "click",

            sendMessage

        );

    }


    /*
    ===============================
    TOUCHE ENTREE
    ===============================
    */

    if (messageInput) {

        messageInput.addEventListener(

            "keydown",

            function (e) {

                if (

                    e.key === "Enter"

                    &&

                    !e.shiftKey

                ) {

                    e.preventDefault();

                    sendMessage();

                }

            }

        );

    }


    /*
    ===============================
    APERCU FICHIER
    ===============================
    */

    if (fileInput) {

        fileInput.addEventListener(

            "change",

            previewFile

        );

    }


    /*
    ===============================
    OUVERTURE CONVERSATION
    ===============================
    */

    document.querySelectorAll(

        ".open-conversation"

    ).forEach(function (item) {

        item.addEventListener(

            "click",

            function () {

                openConversation(

                    this.dataset.conversation,

                    this.dataset.user,

                    this.dataset.type,

                    this.dataset.name

                );

            }

        );

    });

}



/*
===========================================================
CHARGEMENT DE LA PREMIERE CONVERSATION
===========================================================
*/

function loadFirstConversation() {

    const first = document.querySelector(

        ".conversation-item"

    );

    if (!first) {

        return;

    }

    first.click();

}



/*
===========================================================
INITIALISATION COMPLETE
===========================================================
*/

function initializeMessenger() {

    initializeEvents();

    initializeSocket();

    initializeEmojis();

    loadConversations();

    loadFirstConversation();

}



/*
===========================================================
DOM READY
===========================================================
*/

document.addEventListener(

    "DOMContentLoaded",

    function () {

        initializeMessenger();

    }

);






/*=========================================================
=
=                 CHAPITRE 11
=        FONCTIONS COMPLEMENTAIRES
=
=========================================================*/


/*
===========================================================
AFFICHER UNE NOTIFICATION POPUP
===========================================================
*/

function showPopupNotification(title, message) {

    if (!popupNotification) {

        return;

    }

    popupNotification.querySelector(".popup-header").innerHTML = title;

    popupMessage.innerHTML = escapeHtml(message);

    popupNotification.style.display = "block";

    setTimeout(function () {

        popupNotification.style.display = "none";

    }, 4000);

}



/*
===========================================================
JOUER LE SON DE NOTIFICATION
===========================================================
*/

function playNotificationSound() {

    if (!notifSound) {

        return;

    }

    notifSound.currentTime = 0;

    notifSound.play().catch(function () { });

}



/*
===========================================================
AFFICHER "EN TRAIN D'ECRIRE..."
===========================================================
*/

function showTyping(name) {

    chatUserStatus.innerHTML =

        name + " est en train d'écrire...";

}



/*
===========================================================
SUPPRIMER LE MESSAGE "EN TRAIN D'ECRIRE"
===========================================================
*/

function hideTyping() {

    chatUserStatus.innerHTML = "En ligne";

}



/*
===========================================================
METTRE A JOUR LE STATUT EN LIGNE
===========================================================
*/

function updateOnlineUsers(users) {

    document.querySelectorAll(

        ".conversation-item"

    ).forEach(function (item) {

        const id = item.dataset.user;

        const type = item.dataset.type;

        const key =

            (type === "parent")

                ?

                "parent_" + id

                :

                "user_" + id;

        const status = item.querySelector(

            ".user-status"

        );

        if (!status) {

            return;

        }

        if (users[key]) {

            status.innerHTML =

                '<span class="text-success">● En ligne</span>';

        }

        else {

            status.innerHTML =

                '<span class="text-muted">● Hors ligne</span>';

        }

    });

}



/*
===========================================================
METTRE A JOUR LES BADGES
===========================================================
*/

function updateUnreadBadge(

    conversationId,

    count

) {

    const conversation = document.querySelector(

        '.conversation-item[data-conversation="' +

        conversationId +

        '"]'

    );

    if (!conversation) {

        return;

    }

    const badge =

        conversation.querySelector(

            ".unread-badge"

        );

    if (!badge) {

        return;

    }

    if (count <= 0) {

        badge.classList.add("d-none");

        badge.innerHTML = "";

    }

    else {

        badge.classList.remove("d-none");

        badge.innerHTML = count;

    }

}



/*
===========================================================
MISE A JOUR DERNIER MESSAGE
===========================================================
*/

function updateConversationPreview(

    conversationId,

    message,

    time

) {

    const conversation = document.querySelector(

        '.conversation-item[data-conversation="' +

        conversationId +

        '"]'

    );

    if (!conversation) {

        return;

    }

    const last =

        conversation.querySelector(

            ".last-message"

        );

    const date =

        conversation.querySelector(

            ".text-muted"

        );

    if (last) {

        last.innerHTML = escapeHtml(message);

    }

    if (date) {

        date.innerHTML = time;

    }

}



/*
===========================================================
DEPLACER LA CONVERSATION EN PREMIERE POSITION
===========================================================
*/

function moveConversationToTop(

    conversationId

) {

    const list = document.getElementById(

        "conversation-list"

    );

    const item = document.querySelector(

        '.conversation-item[data-conversation="' +

        conversationId +

        '"]'

    );

    if (

        list

        &&

        item

    ) {

        list.prepend(item);

    }

}



/*
===========================================================
NOTIFICATION COMPLETE
===========================================================
*/

function notifyNewMessage(data) {

    if (

        data.conversation_id == currentConversationId

    ) {

        return;

    }

    playNotificationSound();

    showPopupNotification(

        data.sender_name,

        data.message ||

        "📎 Fichier"

    );

}



/*
===========================================================
EMISSION "UTILISATEUR ECRIT"
===========================================================
*/

let typingTimer = null;

function sendTyping() {

    if (!currentConversationId) {

        return;

    }

    socket.emit(

        "typing",

        {

            conversation_id: currentConversationId

        }

    );

    clearTimeout(

        typingTimer

    );

    typingTimer = setTimeout(function () {

        socket.emit(

            "stop_typing",

            {

                conversation_id: currentConversationId

            }

        );

    }, 1200);

}



/*
===========================================================
DETECTION SAISIE CLAVIER
===========================================================
*/

messageInput.addEventListener(

    "input",

    sendTyping

);



/*
===========================================================
AFFICHAGE SOCKET TYPING
===========================================================
*/

socket.on(

    "typing",

    function (data) {

        if (

            data.conversation_id ==

            currentConversationId

        ) {

            showTyping(

                data.name

            );

        }

    }

);



socket.on(

    "stop_typing",

    function (data) {

        if (

            data.conversation_id ==

            currentConversationId

        ) {

            hideTyping();

        }

    }

);



/*
===========================================================
UTILISATEURS CONNECTES
===========================================================
*/

socket.on(

    "online_users",

    function (users) {

        updateOnlineUsers(users);

    }

);



/*
===========================================================
POPUP NOUVEAU MESSAGE
===========================================================
*/

socket.on(

    "new_message",

    function (data) {

        notifyNewMessage(data);

    }

);
