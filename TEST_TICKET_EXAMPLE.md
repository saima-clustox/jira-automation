# Example Jira Ticket for Testing

Copy this into a new Story in Backlog. The dev description drives everything — no hardcoded URL in the app.

**Summary:** Verify BoardGame home page loads with navigation and game list

**Description:**
```
Website: http://54.162.49.235:8080/

Verify the BoardGame Database home page:
1. Page loads and page body contains "BoardGame" or "Boardgame"
2. Navigation includes links for Home, Login, and Sign-up
3. Page lists game names including Splendor, Clue, and Linkee
4. Footer contains copyright text
5. Page responds within 10 seconds of navigation
```

**Flow:**
1. Create ticket in Backlog with the text above
2. Move to **To Do** → wait ~2 min → attachment `test_SCRUM-XX.py` appears
3. Move to **Ready to Dev** → wait ~3–5 min → pytest runs against the URL in the description; failures become Bug tickets
