var chatHistory = [];
var isDragging = false;
var initialX;
var initialY;
var currentX;
var currentY;

function toggleChat() {
    const chatbot = document.getElementById('chatbot');
    const chatIcon = document.getElementById('chatIcon');

    chatbot.classList.toggle('d-none');
    chatIcon.classList.toggle('d-none');

    if (!chatbot.classList.contains('d-none')) {
        document.getElementById('chatInput').focus();
        if (chatHistory.length === 0) {
            addBotMessage("Hello! I am a virtual assistant for the movie recommendation system. How can I help you?");
        }

        // Reset về vị trí góc dưới trái khi mở
        resetChatbotPosition();
    }
}

// Reset chatbot về vị trí góc dưới trái
function resetChatbotPosition() {
    const chatbot = document.getElementById('chatbot');

    // Xóa tất cả các thuộc tính vị trí cũ
    chatbot.style.left = '20px';
    chatbot.style.top = '';
    chatbot.style.bottom = '90px';
    chatbot.style.right = '';
    chatbot.style.transform = 'none';
}

// Drag and Drop functionality - FIXED
function dragStart(e) {
    if (e.target.classList.contains('chatbot-header')) {
        const chatbot = document.getElementById('chatbot');

        // Ngăn chặn sự kiện mặc định
        e.preventDefault();

        // Lấy vị trí hiện tại của chatbot
        const rect = chatbot.getBoundingClientRect();

        // Chuyển tất cả về left và top để dễ tính toán
        if (chatbot.style.bottom) {
            const bottomValue = parseInt(chatbot.style.bottom) || 90;
            chatbot.style.top = (window.innerHeight - rect.height - bottomValue) + 'px';
            chatbot.style.bottom = '';
        }

        // Lưu vị trí chuột ban đầu
        initialX = e.clientX - rect.left;
        initialY = e.clientY - rect.top;
        isDragging = true;

        // Thay đổi cursor khi kéo
        chatbot.style.cursor = 'move';

        // Thêm event listeners
        document.addEventListener('mousemove', drag);
        document.addEventListener('mouseup', dragEnd);

        return false;
    }
}

function drag(e) {
    if (isDragging) {
        const chatbot = document.getElementById('chatbot');

        // Tính toán vị trí mới
        let newLeft = e.clientX - initialX;
        let newTop = e.clientY - initialY;

        // Giới hạn trong màn hình
        const maxX = window.innerWidth - chatbot.offsetWidth;
        const maxY = window.innerHeight - chatbot.offsetHeight;

        newLeft = Math.max(0, Math.min(newLeft, maxX));
        newTop = Math.max(0, Math.min(newTop, maxY));

        // Áp dụng vị trí mới
        chatbot.style.left = newLeft + 'px';
        chatbot.style.top = newTop + 'px';
        chatbot.style.bottom = '';
        chatbot.style.transform = 'none';
    }
}

function dragEnd() {
    if (isDragging) {
        isDragging = false;
        const chatbot = document.getElementById('chatbot');
        chatbot.style.cursor = 'default';

        // Xóa event listeners
        document.removeEventListener('mousemove', drag);
        document.removeEventListener('mouseup', dragEnd);
    }
}

// Resize functionality - FIXED
function initResize() {
    const chatbot = document.getElementById('chatbot');
    let isResizing = false;
    let startWidth, startHeight, startX, startY;
    let startLeft, startTop;

    chatbot.addEventListener('mousedown', function(e) {
        // Kiểm tra nếu click vào góc resize
        const isResizeHandle = e.offsetX > chatbot.offsetWidth - 20 &&
                               e.offsetY > chatbot.offsetHeight - 20;

        if (isResizeHandle) {
            isResizing = true;
            startWidth = chatbot.offsetWidth;
            startHeight = chatbot.offsetHeight;
            startX = e.clientX;
            startY = e.clientY;

            // Lưu vị trí hiện tại
            startLeft = parseInt(chatbot.style.left) || 20;
            startTop = parseInt(chatbot.style.top) ||
                      (window.innerHeight - chatbot.offsetHeight - 90);

            chatbot.style.cursor = 'se-resize';

            document.addEventListener('mousemove', resize);
            document.addEventListener('mouseup', stopResize);
            e.preventDefault();
            return false;
        }
    });

    function resize(e) {
        if (isResizing) {
            const deltaX = e.clientX - startX;
            const deltaY = e.clientY - startY;

            // Tính kích thước mới
            const newWidth = Math.max(300, Math.min(startWidth + deltaX, 800));
            const newHeight = Math.max(400, Math.min(startHeight + deltaY, 700));

            // Áp dụng kích thước mới
            chatbot.style.width = newWidth + 'px';
            chatbot.style.height = newHeight + 'px';

            // Giữ nguyên vị trí left, chỉ điều chỉnh top nếu cần
            chatbot.style.left = startLeft + 'px';

            // Đảm bảo chatbot không bị kéo ra ngoài màn hình
            const maxLeft = window.innerWidth - newWidth;
            const maxTop = window.innerHeight - newHeight;

            if (startLeft > maxLeft) {
                chatbot.style.left = Math.max(0, maxLeft) + 'px';
            }

            // Điều chỉnh top để chatbot không vượt quá đáy màn hình
            const currentTop = parseInt(chatbot.style.top) || startTop;
            if (currentTop > maxTop) {
                chatbot.style.top = Math.max(0, maxTop) + 'px';
            }
        }
    }

    function stopResize() {
        isResizing = false;
        chatbot.style.cursor = 'default';
        document.removeEventListener('mousemove', resize);
        document.removeEventListener('mouseup', stopResize);
    }
}

// Chat functions (giữ nguyên)
function sendMessage() {
    const input = document.getElementById('chatInput');
    const message = input.value.trim();

    if (!message) return;

    addUserMessage(message);
    input.value = '';
    showTypingIndicator();

    fetch('/api/chat', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({message: message})
    })
    .then(response => response.json())
    .then(data => {
        hideTypingIndicator();
        if (data.success) {
            data.messages.forEach(msg => addBotMessage(msg));
        } else {
            addBotMessage("Sorry, I'm having an issue. Please try again later.");
        }
    })
    .catch(error => {
        hideTypingIndicator();
        addBotMessage("Sorry, the connection has a problem. Please try again.");
    });
}

function addUserMessage(message) {
    const messagesContainer = document.getElementById('chatbot-messages');
    const messageElement = document.createElement('div');
    messageElement.className = 'message user-message';
    messageElement.innerHTML = `<div class="message-content"><div class="message-text">${escapeHtml(message)}</div><div class="message-time">${getCurrentTime()}</div></div>`;
    messagesContainer.appendChild(messageElement);
    scrollToBottom();
    chatHistory.push({ type: 'user', content: message, time: getCurrentTime() });
}

function addBotMessage(message) {
    const messagesContainer = document.getElementById('chatbot-messages');
    const messageElement = document.createElement('div');
    messageElement.className = 'message bot-message';
    messageElement.innerHTML = `<div class="message-content"><div class="message-avatar">🤖</div><div class="message-text">${formatBotMessage(message)}</div><div class="message-time">${getCurrentTime()}</div></div>`;
    messagesContainer.appendChild(messageElement);
    scrollToBottom();
    chatHistory.push({ type: 'bot', content: message, time: getCurrentTime() });
}

function showTypingIndicator() {
    const messagesContainer = document.getElementById('chatbot-messages');
    const typingElement = document.createElement('div');
    typingElement.id = 'typing-indicator';
    typingElement.className = 'message bot-message typing';
    typingElement.innerHTML = '<div class="message-content"><div class="message-avatar">🤖</div><div class="typing-dots"><span></span><span></span><span></span></div></div>';
    messagesContainer.appendChild(typingElement);
    scrollToBottom();
}

function hideTypingIndicator() {
    const typingElement = document.getElementById('typing-indicator');
    if (typingElement) typingElement.remove();
}

function formatBotMessage(message) {
    return escapeHtml(message)
        .replace(/\n/g, '<br>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`(.*?)`/g, '<code>$1</code>');
}

function escapeHtml(unsafe) {
    return unsafe
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function getCurrentTime() {
    return new Date().toLocaleTimeString('vi-VN', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
    });
}

function scrollToBottom() {
    const messagesContainer = document.getElementById('chatbot-messages');
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

// Initialize when page loads
document.addEventListener('DOMContentLoaded', function() {
    // Add event listener for chat input
    document.getElementById('chatInput').addEventListener('keypress', function(e) {
        if (e.key === 'Enter') sendMessage();
    });

    // Initialize drag and drop
    const chatbotHeader = document.querySelector('.chatbot-header');
    if (chatbotHeader) {
        chatbotHeader.addEventListener('mousedown', dragStart);
    }

    // Initialize resize
    initResize();

    // Close chatbot when clicking outside (optional)
    document.addEventListener('click', function(e) {
        const chatbot = document.getElementById('chatbot');
        const chatIcon = document.getElementById('chatIcon');

        if (!chatbot.classList.contains('d-none') &&
            !chatbot.contains(e.target) &&
            !chatIcon.contains(e.target)) {
            chatbot.classList.add('d-none');
            chatIcon.classList.remove('d-none');
        }
    });

    // Xử lý khi thay đổi kích thước cửa sổ
    window.addEventListener('resize', function() {
        const chatbot = document.getElementById('chatbot');
        if (!chatbot.classList.contains('d-none')) {
            // Đảm bảo chatbot không bị kéo ra ngoài màn hình
            const maxLeft = window.innerWidth - chatbot.offsetWidth;
            const maxTop = window.innerHeight - chatbot.offsetHeight;

            const currentLeft = parseInt(chatbot.style.left) || 20;
            const currentTop = parseInt(chatbot.style.top) ||
                             (window.innerHeight - chatbot.offsetHeight - 90);

            if (currentLeft > maxLeft) {
                chatbot.style.left = Math.max(20, maxLeft) + 'px';
            }

            if (currentTop > maxTop) {
                chatbot.style.top = Math.max(0, maxTop) + 'px';
            }
        }
    });
});