/* Dynamic UI Interactions for Resume Screening System */

document.addEventListener('DOMContentLoaded', () => {
    // 1. Auto-dismiss flash alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            alert.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
            alert.style.opacity = '0';
            alert.style.transform = 'translateY(-10px)';
            setTimeout(() => {
                alert.remove();
            }, 500);
        }, 5000);
    });

    // 2. Drag & Drop File Upload Zone Handlers
    const uploadZone = document.getElementById('upload-zone');
    const fileInput = document.getElementById('resumes');
    
    if (uploadZone && fileInput) {
        const fileListText = document.getElementById('file-list-text');
        
        // Clicks on zone trigger file input click
        uploadZone.addEventListener('click', () => {
            fileInput.click();
        });

        // Add drag state classes
        ['dragenter', 'dragover'].forEach(eventName => {
            uploadZone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                uploadZone.classList.add('dragover');
            }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
            uploadZone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                uploadZone.classList.remove('dragover');
            }, false);
        });

        // Drop files to input
        uploadZone.addEventListener('drop', (e) => {
            const dt = e.dataTransfer;
            const files = dt.files;
            
            if (files.length > 0) {
                fileInput.files = files;
                updateFileList(files, fileListText);
            }
        });

        // Listen for standard click file selections
        fileInput.addEventListener('change', () => {
            if (fileInput.files.length > 0) {
                updateFileList(fileInput.files, fileListText);
            }
        });
    }

    // 3. Floating Chatbot Interactive Controller
    const chatToggle = document.getElementById('chat-toggle');
    const chatWindow = document.getElementById('chat-window');
    const chatClose = document.getElementById('chat-close');
    const chatForm = document.getElementById('chat-form');
    const chatInput = document.getElementById('chat-input');
    const chatMessages = document.getElementById('chat-messages');
    const chatTyping = document.getElementById('chat-typing');
    const chatNotification = document.getElementById('chat-notification');

    if (chatToggle && chatWindow) {
        // Toggle Chat Window
        chatToggle.addEventListener('click', () => {
            if (chatWindow.style.display === 'none' || !chatWindow.style.display) {
                chatWindow.style.display = 'flex';
                chatNotification.style.display = 'none';
                scrollChatToBottom();
                chatInput.focus();
            } else {
                chatWindow.style.display = 'none';
            }
        });

        // Close Chat Window
        if (chatClose) {
            chatClose.addEventListener('click', () => {
                chatWindow.style.display = 'none';
            });
        }

        // Chat File Upload handlers
        const chatAttachBtn = document.getElementById('chat-attach-btn');
        const chatFileInput = document.getElementById('chat-file-input');

        if (chatAttachBtn && chatFileInput) {
            chatAttachBtn.addEventListener('click', () => {
                chatFileInput.click();
            });

            chatFileInput.addEventListener('change', () => {
                const file = chatFileInput.files[0];
                if (!file) return;

                // Add bubble showing file selection
                appendMessageBubble(`📎 Uploading file: ${file.name}`, 'user-bubble');
                scrollChatToBottom();

                // Show typing loader
                if (chatTyping) chatTyping.classList.remove('d-none');
                scrollChatToBottom();

                // Create Form Data
                const formData = new FormData();
                formData.append('file', file);

                // Upload
                fetch('/chat/upload', {
                    method: 'POST',
                    body: formData
                })
                .then(response => {
                    if (!response.ok) {
                        throw new Error('Upload request failed.');
                    }
                    return response.json();
                })
                .then(data => {
                    if (chatTyping) chatTyping.classList.add('d-none');
                    
                    const renderedHtml = typeof marked !== 'undefined' ? marked.parse(data.reply) : `<p>${data.reply}</p>`;
                    appendMessageBubble(renderedHtml, 'agent-bubble', true);
                    scrollChatToBottom();
                    
                    // Reset input
                    chatFileInput.value = '';
                })
                .catch(err => {
                    if (chatTyping) chatTyping.classList.add('d-none');
                    appendMessageBubble(`⚠️ File upload error: ${err.message}`, 'agent-bubble');
                    scrollChatToBottom();
                    chatFileInput.value = '';
                });
            });
        }

        // Send message form handler
        if (chatForm && chatInput && chatMessages) {
            chatForm.addEventListener('submit', (e) => {
                e.preventDefault();
                const userMessage = chatInput.value.trim();
                if (!userMessage) return;

                // Add User bubble
                appendMessageBubble(userMessage, 'user-bubble');
                chatInput.value = '';
                scrollChatToBottom();

                // Show typing loader
                if (chatTyping) chatTyping.classList.remove('d-none');
                scrollChatToBottom();

                // Send request to API
                fetch('/chat', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ message: userMessage })
                })
                .then(response => {
                    if (!response.ok) {
                        throw new Error('Network error processing request');
                    }
                    return response.json();
                })
                .then(data => {
                    // Hide typing loader
                    if (chatTyping) chatTyping.classList.add('d-none');
                    
                    // Render reply with Marked markdown support
                    const markdownReply = data.reply || "No reply generated.";
                    const renderedHtml = typeof marked !== 'undefined' ? marked.parse(markdownReply) : `<p>${markdownReply}</p>`;
                    
                    appendMessageBubble(renderedHtml, 'agent-bubble', true);
                    scrollChatToBottom();
                })
                .catch(err => {
                    if (chatTyping) chatTyping.classList.add('d-none');
                    appendMessageBubble(`⚠️ Failed to communicate: ${err.message}`, 'agent-bubble');
                    scrollChatToBottom();
                });
            });
        }
    }

    function appendMessageBubble(content, className, isHtml = false) {
        if (!chatMessages) return;
        const bubble = document.createElement('div');
        bubble.className = `chat-bubble ${className} mb-3 p-3 rounded-3`;
        if (isHtml) {
            bubble.innerHTML = content;
        } else {
            const p = document.createElement('p');
            p.className = 'mb-0 text-light small';
            p.textContent = content;
            bubble.appendChild(p);
        }
        chatMessages.appendChild(bubble);
    }

    function scrollChatToBottom() {
        if (!chatMessages) return;
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }
});

// Update the list of files to upload visual indicators
function updateFileList(files, targetTextElement) {
    if (!targetTextElement) return;
    
    const count = files.length;
    if (count === 1) {
        targetTextElement.innerHTML = `<span class="text-white fw-bold"><i class="bi bi-file-earmark-check"></i> Selected: ${files[0].name}</span>`;
    } else {
        targetTextElement.innerHTML = `<span class="text-white fw-bold"><i class="bi bi-files"></i> ${count} files ready to screen</span>`;
    }
}
