(function () {
    const root = document.documentElement;
    const toggle = document.getElementById('themeToggle');
    const savedTheme = localStorage.getItem('theme') || 'dark';

    root.setAttribute('data-theme', savedTheme);

    if (toggle) {
        toggle.textContent = savedTheme === 'dark' ? 'Light' : 'Dark';
        toggle.addEventListener('click', function () {
            const current = root.getAttribute('data-theme') || 'dark';
            const next = current === 'dark' ? 'light' : 'dark';
            root.setAttribute('data-theme', next);
            localStorage.setItem('theme', next);
            toggle.textContent = next === 'dark' ? 'Light' : 'Dark';
        });
    }
})();
