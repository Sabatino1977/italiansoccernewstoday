document.addEventListener('DOMContentLoaded', function() {
    
    // ==========================================
    // MOBILE NAVIGATION TOGGLE
    // ==========================================
    const menuBtn = document.getElementById('menu-btn');
    const navMenu = document.querySelector('.nav-menu');
    
    if (menuBtn && navMenu) {
        menuBtn.addEventListener('click', function() {
            if (navMenu.style.display === 'flex') {
                navMenu.style.display = 'none';
            } else {
                navMenu.style.display = 'flex';
                navMenu.style.flexDirection = 'column';
                navMenu.style.position = 'absolute';
                navMenu.style.top = '100%';
                navMenu.style.left = '0';
                navMenu.style.width = '100%';
                navMenu.style.background = 'var(--bg-main)';
                navMenu.style.padding = '20px';
                navMenu.style.borderBottom = '1px solid var(--border-color)';
                navMenu.style.gap = '15px';
            }
        });
    }

    // ==========================================
    // REAL-TIME SEARCH & FILTER
    // ==========================================
    const searchInput = document.getElementById('global-search');
    
    if (searchInput) {
        searchInput.addEventListener('input', function() {
            filterArticles(this.value.trim().toLowerCase());
        });
        
        // Handle enter key to blur/confirm
        searchInput.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                this.blur();
            }
        });
        
        // Parse Query Parameter (e.g. ?search=milan)
        const urlParams = new URLSearchParams(window.location.search);
        const searchQuery = urlParams.get('search');
        
        if (searchQuery) {
            searchInput.value = searchQuery;
            // Highlight search input
            searchInput.focus();
            // Wait slightly for cards to load and execute search
            setTimeout(() => {
                filterArticles(searchQuery.trim().toLowerCase());
            }, 100);
        }
    }
    
    function filterArticles(query) {
        const cards = document.querySelectorAll('.post-card');
        const featuredCard = document.querySelector('.featured-card');
        let visibleCount = 0;
        
        cards.forEach(card => {
            const title = card.querySelector('.post-title').textContent.toLowerCase();
            const excerpt = card.querySelector('.post-excerpt').textContent.toLowerCase();
            const category = card.querySelector('.tag').textContent.toLowerCase();
            
            if (title.includes(query) || excerpt.includes(query) || category.includes(query)) {
                card.style.display = 'flex';
                card.style.opacity = '1';
                card.style.transform = 'scale(1)';
                visibleCount++;
            } else {
                card.style.opacity = '0';
                card.style.transform = 'scale(0.95)';
                // Delay hiding to allow scale down animation
                setTimeout(() => {
                    if (card.style.opacity === '0') {
                        card.style.display = 'none';
                    }
                }, 200);
            }
        });
        
        // Handle Featured Card visibility during search
        if (featuredCard) {
            const fTitle = featuredCard.querySelector('.featured-title').textContent.toLowerCase();
            const fExcerpt = featuredCard.querySelector('.featured-excerpt').textContent.toLowerCase();
            const fCategory = featuredCard.querySelector('.tag').textContent.toLowerCase();
            
            if (query === "") {
                featuredCard.style.display = 'grid';
                featuredCard.style.opacity = '1';
            } else if (fTitle.includes(query) || fExcerpt.includes(query) || fCategory.includes(query)) {
                featuredCard.style.display = 'grid';
                featuredCard.style.opacity = '1';
            } else {
                featuredCard.style.opacity = '0';
                setTimeout(() => {
                    if (featuredCard.style.opacity === '0') {
                        featuredCard.style.display = 'none';
                    }
                }, 200);
            }
        }
        
        // Show "No results" message if no articles match
        let noResultsMsg = document.getElementById('no-results-message');
        
        if (visibleCount === 0 && query !== "") {
            if (!noResultsMsg) {
                noResultsMsg = document.createElement('div');
                noResultsMsg.id = 'no-results-message';
                noResultsMsg.style.textAlign = 'center';
                noResultsMsg.style.padding = '40px';
                noResultsMsg.style.color = 'var(--text-secondary)';
                noResultsMsg.style.fontSize = '18px';
                noResultsMsg.innerHTML = `<i class="fa-solid fa-face-frown" style="font-size: 36px; color: var(--accent-purple); margin-bottom: 15px; display: block;"></i> No articles found matching "${query}"`;
                
                const grid = document.querySelector('.news-grid');
                if (grid) {
                    grid.after(noResultsMsg);
                }
            } else {
                noResultsMsg.style.display = 'block';
                noResultsMsg.innerHTML = `<i class="fa-solid fa-face-frown" style="font-size: 36px; color: var(--accent-purple); margin-bottom: 15px; display: block;"></i> No articles found matching "${query}"`;
            }
        } else if (noResultsMsg) {
            noResultsMsg.style.display = 'none';
        }
    }
});
