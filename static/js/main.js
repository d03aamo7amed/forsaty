/**
 * Forsaty | فرصتي — Shared Interactive UI & Real-Data Chart Helpers
 */

document.addEventListener('DOMContentLoaded', function () {
    // 1. Auto-dismiss alert notifications after 6 seconds
    const autoDismissAlerts = document.querySelectorAll('.alert-dismissible');
    autoDismissAlerts.forEach(function (alert) {
        setTimeout(function () {
            if (typeof bootstrap !== 'undefined' && bootstrap.Alert) {
                const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
                if (bsAlert) {
                    bsAlert.close();
                }
            }
        }, 6000);
    });

    // 2. Active navigation link state
    const currentPath = window.location.pathname;
    const navLinks = document.querySelectorAll('.forsaty-navbar .nav-link');
    navLinks.forEach(function (link) {
        const href = link.getAttribute('href');
        if (!href) return;
        if (href === '/' && currentPath === '/') {
            link.classList.add('active');
        } else if (href !== '/' && currentPath.startsWith(href)) {
            link.classList.add('active');
        }
    });

    // 3. Shared password visibility toggles
    document.querySelectorAll('.toggle-password-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
            const input = document.getElementById(this.dataset.target);
            const icon = this.querySelector('i');
            if (!input || !icon) return;
            if (input.type === 'password') {
                input.type = 'text';
                icon.classList.remove('fa-eye');
                icon.classList.add('fa-eye-slash');
            } else {
                input.type = 'password';
                icon.classList.remove('fa-eye-slash');
                icon.classList.add('fa-eye');
            }
        });
    });

    // 4. Smooth scroll-reveal animation
    const animatedElements = document.querySelectorAll('.animate-on-scroll');
    if (animatedElements.length > 0) {
        if ('IntersectionObserver' in window) {
            const observer = new IntersectionObserver(function (entries) {
                entries.forEach(function (entry) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add('animated');
                        observer.unobserve(entry.target);
                    }
                });
            }, { threshold: 0.08, rootMargin: '0px 0px -24px 0px' });

            animatedElements.forEach(function (el) {
                observer.observe(el);
            });
        } else {
            animatedElements.forEach(function (el) {
                el.classList.add('animated');
            });
        }
    }

    // 5. Radial progress ring SVG setup
    document.querySelectorAll('[data-ring-pct]').forEach(function (circle) {
        const pct = Math.max(0, Math.min(100, parseFloat(circle.dataset.ringPct || '0')));
        const r = parseFloat(circle.getAttribute('r') || '44');
        const circumference = 2 * Math.PI * r;
        circle.style.strokeDasharray = circumference;
        circle.style.strokeDashoffset = circumference - (pct / 100) * circumference;
    });

    // 6. Real-data SVG Donut Chart initializer (for Admin / Teacher dashboards)
    document.querySelectorAll('[data-forsaty-donut]').forEach(function (container) {
        try {
            const items = JSON.parse(container.dataset.forsatyDonut || '[]');
            const total = items.reduce(function (acc, item) { return acc + (Number(item.value) || 0); }, 0);
            const svgEl = container.querySelector('svg');
            if (!svgEl) return;

            const radius = 52;
            const circumference = 2 * Math.PI * radius;
            let offset = 0;

            // Clear old segments
            svgEl.querySelectorAll('.donut-segment').forEach(function (n) { n.remove(); });

            if (total <= 0) {
                const emptyCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
                emptyCircle.setAttribute('class', 'donut-segment');
                emptyCircle.setAttribute('cx', '70');
                emptyCircle.setAttribute('cy', '70');
                emptyCircle.setAttribute('r', String(radius));
                emptyCircle.setAttribute('fill', 'none');
                emptyCircle.setAttribute('stroke', '#E5DEC9');
                emptyCircle.setAttribute('stroke-width', '16');
                svgEl.appendChild(emptyCircle);
                return;
            }

            items.forEach(function (item) {
                const val = Number(item.value) || 0;
                if (val <= 0) return;
                const segLength = (val / total) * circumference;
                const seg = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
                seg.setAttribute('class', 'donut-segment');
                seg.setAttribute('cx', '70');
                seg.setAttribute('cy', '70');
                seg.setAttribute('r', String(radius));
                seg.setAttribute('fill', 'none');
                seg.setAttribute('stroke', item.color || '#17243D');
                seg.setAttribute('stroke-width', '16');
                seg.setAttribute('stroke-dasharray', segLength + ' ' + circumference);
                seg.setAttribute('stroke-dashoffset', String(-offset));
                svgEl.appendChild(seg);
                offset += segLength;
            });
        } catch (err) {
            // Silently ignore malformed chart JSON
        }
    });
});
