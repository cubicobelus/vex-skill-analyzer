import tkinter
import customtkinter
import sqlite3
from tkinter import font

# Global variables for database connection and cursor
global dbconnection, dbcursor, RSI_page_number, Skills_page_number

# Connect to the SQLite database
dbconnection = sqlite3.connect("VRCv5OUstats.db")
dbcursor = dbconnection.cursor()

# Initialize the page numbers
RSI_page_number = 1
Skills_page_number = 1
Event_page_number = 1
TeamList_page_number = 1
page_size = 100

# All SQL queries called in code
RSIqry = """
SELECT ROW_NUMBER() OVER (ORDER BY RSI DESC) AS rank, Team.RSI, Team.TeamNumber, Team.TeamName 
FROM Team 
ORDER BY Team.RSI DESC 
LIMIT ? OFFSET ?"""

TeamStatsqry = """
SELECT TeamName, GradeLevel, MatchesPlayed, Wins, Losses, Ties, WinRate, AverageScored, AverageScoredAgainst, MarginOfVictory, SkillsHighScore, DriverHighScore, ProgrammingHighScore, AverageAPsMatch 
FROM Team
WHERE TeamNumber = ? COLLATE NOCASE"""

Skillsqry = """
SELECT ROW_NUMBER() OVER (ORDER BY SkillsHighScore DESC) AS rank, Team.SkillsHighScore, Team.TeamNumber, Team.TeamName 
FROM Team 
ORDER BY Team.SkillsHighScore DESC 
LIMIT ? OFFSET ?"""

TeamSearchqry = """
SELECT TeamNumber, TeamName, TeamLocation, RobotName, GradeLevel, MatchesPlayed, Wins, Losses, Ties, WinRate, QualMatchCount, AverageScored, AverageScoredAgainst, MarginOfVictory, AverageWPsMatch, AverageAPsMatch, QualWins, AverageAWPSMatch, SkillsHighScore, DriverHighScore, ProgrammingHighScore 
FROM Team 
WHERE TeamNumber = ? COLLATE NOCASE"""

Eventsqry = """
SELECT Event.EventCode, Event.EventName, Event.EventRegion, Event.EventDate 
FROM Event 
ORDER BY Event.EventCode ASC 
LIMIT ? OFFSET ?"""

TeamListqry = """
SELECT Team.TeamNumber, Team.TeamName, Team.TeamLocation
FROM Team 
ORDER BY TeamNumber ASC
LIMIT ? OFFSET ?"""


# Set appearance mode and color theme for customtkinter
customtkinter.set_appearance_mode("Dark")  # Modes: "System" (standard), "Dark", "Light"
customtkinter.set_default_color_theme("blue")  # Themes: "blue" (standard), "green", "dark-blue"

# Set standard font for project 
custom_font = "Bahnschrift SemiBold"

def format_team_data(team_data):
    # Get the column names from the cursor description
    columns = [description[0] for description in dbcursor.description]
    # Mapping between database column names and display names
    column_mapping = {
        "TeamNumber": "Team Number",
        "TeamName": "Team Name",
        "SkillsHighScore": "Skills High Score",
    }
    # Format team data using the mapped names
    formatted_data = "\n".join([f"{column_mapping.get(columns[i], columns[i])}: {team_data[i]}" for i in range(len(columns))])
    return formatted_data


def get_team_data(team_number):
    # Query the database for team data based on team number
    result = dbcursor.execute(TeamStatsqry, (team_number,))
    team_data = result.fetchone()
    return team_data


# Define the main application class
class App(customtkinter.CTk):
    def __init__(gui):
        super().__init__()

        # Set window size and title
        gui.geometry("1000x500")
        gui.title("TSA Software Development - Alex and Ethan")

        # Create tab view
        gui.tabview = customtkinter.CTkTabview(gui, width=1500, height=700)
        gui.tabview.grid(row=0, column=0, padx=(20, 20), pady=(20, 20), sticky="nsew")
        gui.tabview.add("Leaderboards")
        gui.tabview.add("Team List")
        gui.tabview.add("Team Stats")
        gui.tabview.add("Match Predictor")
        gui.tabview.add("Events")
        gui.tabview.tab("Match Predictor").grid_rowconfigure(1, weight=1)
        gui.tabview.tab("Match Predictor").grid_columnconfigure(1, weight=1)
        

        # Initialize Leaderboards page
        gui.RSI_label = customtkinter.CTkLabel(gui.tabview.tab("Leaderboards"), text="Robotics Skill Index:", font=(custom_font, 20))
        gui.RSI_label.grid(row=0, column=0, columnspan=2, padx=20, pady=(10, 0))

        gui.Skills_label = customtkinter.CTkLabel(gui.tabview.tab("Leaderboards"), text="HighCombinedSkills:", font=(custom_font, 20))
        gui.Skills_label.grid(row=0, column=2, columnspan=2, padx=20, pady=(10, 0))

        gui.eventstextbox = customtkinter.CTkTextbox(gui.tabview.tab("Events"), font=(custom_font, 18), width=1450, height=600)
        gui.eventstextbox.grid(row=0, column=0, columnspan=10, padx=(20, 20), pady=(20, 0), sticky="nsew")

        gui.rsitextbox = customtkinter.CTkTextbox(gui.tabview.tab("Leaderboards"), font=(custom_font, 18), width=700, height=600)
        gui.skillstextbox = customtkinter.CTkTextbox(gui.tabview.tab("Leaderboards"), font=(custom_font, 18), width=700, height=600)
        gui.rsitextbox.grid(row=1, column=0, columnspan=2, padx=(20, 0), pady=(20, 0), sticky="w")
        gui.skillstextbox.grid(row=1, column=2, columnspan=2, padx=(20, 0), pady=(20, 0), sticky="e")


        gui.TeamList = customtkinter.CTkTextbox(gui.tabview.tab("Team List"), font=(custom_font, 18), width=1450, height=600)
        gui.TeamList.grid(row=1, column=0, columnspan=2, padx=(20, 0), pady=(20, 0), sticky="nsew")

        # Create navigation buttons for RSI
        gui.RSI_next_page_button = customtkinter.CTkButton(gui.tabview.tab("Leaderboards"), width=100, font=(custom_font, 15), text="Next Page", command=gui.next_page_rsi)
        gui.RSI_next_page_button.grid(row=2, column=1, padx=20, pady=10)
        gui.RSI_prev_page_button = customtkinter.CTkButton(gui.tabview.tab("Leaderboards"), width=100, font=(custom_font, 15), text="Previous Page", command=gui.prev_page_rsi)
        gui.RSI_prev_page_button.grid(row=2, column=0, padx=20, pady=10)

        # Create navigation buttons for Skills
        gui.Skills_next_page_button = customtkinter.CTkButton(gui.tabview.tab("Leaderboards"), width=100, font=(custom_font, 15), text="Next Page", command=gui.next_page_skills)
        gui.Skills_next_page_button.grid(row=2, column=3, padx=20, pady=10)
        gui.Skills_prev_page_button = customtkinter.CTkButton(gui.tabview.tab("Leaderboards"), width=100, font=(custom_font, 15), text="Previous Page", command=gui.prev_page_skills)
        gui.Skills_prev_page_button.grid(row=2, column=2, padx=20, pady=10)

        # Create navigation buttons for Events
        gui.Events_next_page_button = customtkinter.CTkButton(gui.tabview.tab("Events"), width=100, text="Next Page", command=gui.next_page_events)
        gui.Events_next_page_button.grid(row=2, column=1, padx=20, pady=10)
        gui.Events_prev_page_button = customtkinter.CTkButton(gui.tabview.tab("Events"), width=100, text="Previous Page", command=gui.prev_page_events)
        gui.Events_prev_page_button.grid(row=2, column=0, padx=20, pady=10)

        # Create navigation buttons for RSI
        gui.TeamList_next_page_button = customtkinter.CTkButton(gui.tabview.tab("Team List"), width=100, font=(custom_font, 15), text="Next Page", command=gui.next_page_TeamList)
        gui.TeamList_next_page_button.grid(row=2, column=1, padx=20, pady=10)
        gui.TeamList_prev_page_button = customtkinter.CTkButton(gui.tabview.tab("Team List"), width=100, font=(custom_font, 15), text="Previous Page", command=gui.prev_page_TeamList)
        gui.TeamList_prev_page_button.grid(row=2, column=0, padx=20, pady=10)

        # Create textbox for team stats
        gui.team_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Team Stats"), font=(custom_font, 18), width=1450, height=600)
        gui.team_textbox.grid(row=1, column=0, columnspan=10, padx=(20, 20), pady=(20, 0), sticky="nsew")
        gui.team_textbox.configure(state="disabled")



        
        # Create entry box for team stats
        gui.entry = customtkinter.CTkEntry(gui.tabview.tab("Team Stats"), width=100, font=(custom_font, 15), placeholder_text="Enter Team Number Here")
        gui.entry.grid(row=0, column=0, padx=(20, 0), pady=(20, 20), sticky="nsew")

        # Create a search button for team stats
        gui.searchbutton = customtkinter.CTkButton(gui.tabview.tab("Team Stats"), width=100, font=(custom_font, 15), text="Search", command=gui.search_team)
        gui.searchbutton.grid(row=0, column=1, padx=(0, 20), pady=(20, 20), sticky="nsew") 


        # Create 4 entry widgets for the Match Predictor tab 
        gui.entry_red1 = customtkinter.CTkEntry(gui.tabview.tab("Match Predictor"), width=400, font=(custom_font, 15), placeholder_text="Red Team 1", justify="center")
        gui.entry_red1.grid(row=0, column=0, padx=(20, 20), pady=(20, 20), sticky="nw")

        gui.red1_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 18), fg_color = "darkred", width=400, height=260)
        gui.red1_textbox.grid(row=1, column=0, padx=(20, 20), pady=(0, 20), sticky="nw")
        gui.red1_textbox.configure(state="disabled")

        gui.entry_red2 = customtkinter.CTkEntry(gui.tabview.tab("Match Predictor"), width=400, font=(custom_font, 15), placeholder_text="Red Team 2", justify="center")
        gui.entry_red2.grid(row=2, column=0, padx=(20, 20), pady=(0, 20), sticky="sw")

        gui.red2_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 18), fg_color = "darkred", width=400, height=260)
        gui.red2_textbox.grid(row=3, column=0, padx=(20, 20), pady=(0, 20), sticky="sw")
        gui.red2_textbox.configure(state="disabled")

        gui.entry_blue1 = customtkinter.CTkEntry(gui.tabview.tab("Match Predictor"), width=400, font=(custom_font, 15), placeholder_text="Blue Team 1", justify="center")
        gui.entry_blue1.grid(row=0, column=2, padx=(20, 20), pady=(20, 0), sticky="ne")

        gui.blue1_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 18), fg_color = "darkblue", width=400, height=260)
        gui.blue1_textbox.grid(row=1, column=2, padx=(20, 20), pady=(0, 20), sticky="ne")
        gui.blue1_textbox.configure(state="disabled")

        gui.entry_blue2 = customtkinter.CTkEntry(gui.tabview.tab("Match Predictor"), width=400, font=(custom_font, 15), placeholder_text="Blue Team 2", justify="center")
        gui.entry_blue2.grid(row=2, column=2, padx=(20, 20), pady=(0, 20), sticky="se")

        gui.blue2_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 18), fg_color = "darkblue", width=400, height=260)
        gui.blue2_textbox.grid(row=3, column=2, padx=(20, 20), pady=(0, 20), sticky="se")
        gui.blue2_textbox.configure(state="disabled")

        # Create predict button for match predictor
        gui.predict_button = customtkinter.CTkButton(gui.tabview.tab("Match Predictor"), text="Predict", font=(custom_font, 20), width=50, height=25, command=gui.predict_match)
        gui.predict_button.grid(row=2, column=1, padx=(200, 200), pady=(40, 20), sticky="nsew")

        gui.prediction_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 18), width=200, height=25)
        gui.prediction_textbox.grid(row=3, column=1, padx=(140, 140), pady=(20, 200), sticky="nsew")
        gui.prediction_textbox.configure(state="disabled")

        gui.red_team_score_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 80), text_color="darkred", width=140, height=100)
        gui.red_team_score_textbox.grid(row=1, column=1, padx=(20, 0), pady=(20, 0), sticky="w")
        gui.red_team_score_textbox.configure(state="disabled")

        gui.blue_team_score_textbox = customtkinter.CTkTextbox(gui.tabview.tab("Match Predictor"), font=(custom_font, 80), text_color="darkblue", width=140, height=100)
        gui.blue_team_score_textbox.grid(row=1, column=1, padx=(0, 20), pady=(20, 0), sticky="e")
        gui.blue_team_score_textbox.configure(state="disabled")

        # Populate RSI leaderboard
        result = dbcursor.execute(RSIqry, (page_size, (RSI_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{team[0]} : {round(team[1],1)} - {team[2]} - {team[3]}" for team in result])
        gui.rsitextbox.configure(state="normal")
        gui.rsitextbox.delete("1.0", tkinter.END)
        gui.rsitextbox.insert("0.0", formatted_teams)
        gui.rsitextbox.configure(state="disabled")

        # Populate Skills leaderboard
        result = dbcursor.execute(Skillsqry, (page_size, (Skills_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{round(team[0], 1)} : {team[1]} - {team[2]} - {team[3]}" for team in result])
        gui.skillstextbox.configure(state="normal")
        gui.skillstextbox.delete("1.0", tkinter.END)
        gui.skillstextbox.insert("0.0", formatted_teams)
        gui.skillstextbox.configure(state="disabled")

        # Populate Events 
        result = dbcursor.execute(Eventsqry, (page_size, (Event_page_number - 1) * page_size))
        formatted_events = "\n".join([f"#{event[0]} - {event[1]}" for event in result])
        gui.eventstextbox.configure(state="normal")
        gui.eventstextbox.delete("1.0", tkinter.END)
        gui.eventstextbox.insert("0.0", formatted_events)
        gui.eventstextbox.configure(state="disabled")

        # Populate custom leaderboard
        result = dbcursor.execute(TeamListqry, (page_size, (TeamList_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{team[0]} - {team[1]} - {team[2]}" for team in result])
        gui.TeamList.configure(state="normal")
        gui.TeamList.delete("1.0", tkinter.END)
        gui.TeamList.insert("0.0", formatted_teams)
        gui.TeamList.configure(state="disabled")

  
    # Function to handle RSI next page event
    def next_page_rsi(gui):
        global RSI_page_number
        RSI_page_number += 1
        result = dbcursor.execute(RSIqry, (page_size, (RSI_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{team[0]} : {round(team[1],1)} - {team[2]} - {team[3]}" for team in result])
        gui.rsitextbox.configure(state="normal")
        gui.rsitextbox.delete("1.0", tkinter.END)
        gui.rsitextbox.insert("0.0", formatted_teams)
        gui.rsitextbox.configure(state="disabled")

    # Function to handle RSI previous page event
    def prev_page_rsi(gui):
        global RSI_page_number
        RSI_page_number = max(1, RSI_page_number - 1)
        result = dbcursor.execute(RSIqry, (page_size, (RSI_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{team[0]} : {round(team[1],1)} - {team[2]} - {team[3]}" for team in result])
        gui.rsitextbox.configure(state="normal")
        gui.rsitextbox.delete("1.0", tkinter.END)
        gui.rsitextbox.insert("0.0", formatted_teams)
        gui.rsitextbox.configure(state="disabled")

    # Function to handle Skills next page event
    def next_page_skills(gui):
        global Skills_page_number
        Skills_page_number += 1
        result = dbcursor.execute(Skillsqry, (page_size, (Skills_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{round(team[0], 1)} : {team[1]} - {team[2]} - {team[3]}" for team in result])
        gui.skillstextbox.configure(state="normal")
        gui.skillstextbox.delete("1.0", tkinter.END)
        gui.skillstextbox.insert("0.0", formatted_teams)
        gui.skillstextbox.configure(state="disabled")

    # Function to handle Skills previous page event
    def prev_page_skills(gui):
        global Skills_page_number
        Skills_page_number = max(1, Skills_page_number - 1)
        result = dbcursor.execute(Skillsqry, (page_size, (Skills_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{round(team[0], 1)} : {team[1]} - {team[2]} - {team[3]}" for team in result])
        gui.skillstextbox.configure(state="normal")
        gui.skillstextbox.delete("1.0", tkinter.END)
        gui.skillstextbox.insert("0.0", formatted_teams)
        gui.skillstextbox.configure(state="disabled")

    # Function to handle Events next page event
    def next_page_events(gui):
        global Event_page_number
        Event_page_number += 1
        result = dbcursor.execute(Eventsqry, (page_size, (Event_page_number - 1) * page_size))
        formatted_events = "\n".join([f"#{event[0]} - {event[1]}" for event in result])
        gui.eventstextbox.configure(state="normal")
        gui.eventstextbox.delete("1.0", tkinter.END)
        gui.eventstextbox.insert("0.0", formatted_events)
        gui.eventstextbox.configure(state="disabled")

    # Function to handle Events previous page event
    def prev_page_events(gui):
        global Event_page_number
        Event_page_number = max(1, Event_page_number - 1)
        result = dbcursor.execute(Eventsqry, (page_size, (Event_page_number - 1) * page_size))
        formatted_events = "\n".join([f"#{event[0]} - {event[1]}" for event in result])
        gui.eventstextbox.configure(state="normal")
        gui.eventstextbox.delete("1.0", tkinter.END)
        gui.eventstextbox.insert("0.0", formatted_events)
        gui.eventstextbox.configure(state="disabled")

    # Function to handle TeamList next page event
    def next_page_TeamList(gui):
        global TeamList_page_number
        TeamList_page_number += 1
        result = dbcursor.execute(TeamListqry, (page_size, (TeamList_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{team[0]} - {team[1]} - {team[2]}" for team in result])
        gui.TeamList.configure(state="normal")
        gui.TeamList.delete("1.0", tkinter.END)
        gui.TeamList.insert("0.0", formatted_teams)
        gui.TeamList.configure(state="disabled")

    # Function to handle TeamList previous page event
    def prev_page_TeamList(gui):
        global TeamList_page_number
        TeamList_page_number = max(1, TeamList_page_number - 1)
        result = dbcursor.execute(TeamListqry, (page_size, (TeamList_page_number - 1) * page_size))
        formatted_teams = "\n".join([f"#{team[0]} - {team[1]} - {team[2]}" for team in result])
        gui.TeamList.configure(state="normal")
        gui.TeamList.delete("1.0", tkinter.END)
        gui.TeamList.insert("0.0", formatted_teams)
        gui.TeamList.configure(state="disabled")


    def search_team(gui):
        team_number = gui.entry.get().strip()  # Get the team number and strip any extra whitespace
        # Query the database for team data based on team_number in a case-insensitive manner
        result = dbcursor.execute(TeamSearchqry, (team_number,))
        team_data = result.fetchone()
        gui.team_textbox.configure(state="normal")
        gui.team_textbox.delete("1.0", tkinter.END)
        if team_data:
            # Get the column names from the cursor description
            columns = [description[0] for description in result.description]
            # Mapping between database column names and display names
            column_mapping = {
                "TeamNumber": "Team Number",
                "TeamName": "Team Name",
                "TeamLocation": "Location",
                "RobotName": "Current Robot Name",
                "GradeLevel": "Grade Level",

                "MatchesPlayed": "Matches Played",
                "Wins": "Wins",  
                "Losses": "Losses",
                "Ties": "Ties",
                "WinRate": "Winning Percentage",
                "AverageScored": "Average Points Scored Per Match",
                "AverageScoredAgainst": "Average Points Scored Against Per Match",
                "MarginOfVictory": "Average Margin of Victory",
                "AverageWPsMatch": "Average Win Points Per Match",
                "AverageAPsMatch": "Average Autonomous Rounds Won Per Match",
                "AverageAWPsMatch": "Average AWP Per Match",

                "SkillsHighScore": "Combined Skills High Score",
                "DriverHighScore": "Driver High Score",
                "ProgrammingHighScore": "Programming High Score",


            }

            # Initialize W/L/T values to zero
            wins_value, losses_value, ties_value = 0, 0, 0

            # Check for Wins, Losses, and Ties columns to combine them
            if "Wins" in columns:
                wins_value = team_data[columns.index("Wins")]
            if "Losses" in columns:
                losses_value = team_data[columns.index("Losses")]
            if "Ties" in columns:
                ties_value = team_data[columns.index("Ties")]

            wlt_value = f"{wins_value}/{losses_value}/{ties_value}"

            # Format team data using the mapped names and apply rounding
            formatted_data = []
            for i, column in enumerate(columns):
                display_name = column_mapping.get(column, column)
                value = team_data[i]
                if column == "TeamNumber": 
                    formatted_value = "Team Stats:"
                    formatted_data.append(f"{formatted_value}")
                    formatted_value = str(value)
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column == "RobotName": #Check if robot name is present, omit if not
                    if value != "":
                        formatted_value = str(value)
                        formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column == "MatchesPlayed":
                    formatted_value = ""
                    formatted_data.append(f"{formatted_value}")
                    formatted_value = "Match Stats:"
                    formatted_data.append(f"{formatted_value}")
                    formatted_value = str(value)
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column == "WinRate":  # Round to 2 decimal places and add a % sign
                    formatted_value = "N/A" if value is None else f"{round(value * 100, 2)}%"
                    formatted_data.append(f"    W/L/T: {wlt_value}")  # Insert W/L/T right after WinRate
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column in {"AverageScored", "AverageScoredAgainst", "MarginOfVictory", "AverageWPsMatch"}:  # Round to 1 decimal place
                    formatted_value = "N/A" if value is None else f"{round(value, 1)}"
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column in {"Wins", "Losses", "Ties", "QualWins"}:  # Skip individual W/L/T columns, and other fields
                    continue
                elif column == "AverageAPsMatch":
                    formatted_value = "N/A" if value is None else f"{round((value/8)*100,2)}%"
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column == "QualMatchCount": # Calculate Qual and Elims Winning Percentages
                    if value > 0:
                        QualWinPercent = team_data[16] / value
                        formatted_value = f"{round((QualWinPercent)*100,2)}%"
                    else:
                        formatted_value = "N/A" # No qualification matches
                    formatted_data.append(f"    Qualification Match Winning Percent: {formatted_value}")
                    ElimWins = team_data[6] - team_data[16]
                    ElimMatches = team_data[5] - value
                    if ElimMatches > 0:
                        ElimWinPercent = ElimWins / ElimMatches
                        formatted_value = f"{round((ElimWinPercent)*100,2)}%"
                    else:
                        formatted_value = "N/A" # No elimination matches
                    formatted_data.append(f"    Elimination Match Winning Percent: {formatted_value}")
                elif column == "AverageAWPsMatch":
                    # AWPs earned per qualification match: win points minus 2 per qualification win
                    QualMatches = team_data[10]
                    if QualMatches > 0 and team_data[14] is not None:
                        AWPs = max(0, round(team_data[14] * QualMatches - team_data[16] * 2))
                        formatted_value = f"{round((AWPs / QualMatches)*100,2)}%" # Round Percents
                    else:
                        formatted_value = "N/A"
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                elif column == "SkillsHighScore":  
                    formatted_value = ""
                    formatted_data.append(f"{formatted_value}")
                    formatted_value = "Skills Challenge:"
                    formatted_data.append(f"{formatted_value}")
                    formatted_value = str(value)
                    formatted_data.append(f"    {display_name}: {formatted_value}")
                else:
                    formatted_value = str(value)
                    formatted_data.append(f"    {display_name}: {formatted_value}")
            
            gui.team_textbox.insert("0.0", "\n".join(formatted_data))
        else:
            gui.team_textbox.insert("0.0", "No team data found.") #Error Message for if no team found
        gui.team_textbox.configure(state="disabled")

    def predict_match(gui):
        # Retrieve team numbers from entry widgets
        r1_number = gui.entry_red1.get().strip()
        r2_number = gui.entry_red2.get().strip()
        b1_number = gui.entry_blue1.get().strip()
        b2_number = gui.entry_blue2.get().strip()

        # Query the database for team data based on team numbers
        r1_data = get_team_data(r1_number)
        r2_data = get_team_data(r2_number)
        b1_data = get_team_data(b1_number)
        b2_data = get_team_data(b2_number)

        # Define a helper function to format team data
        def format_team_data(team_data):
            if team_data:
                win_rate = "N/A" if team_data[6] is None else f"{team_data[6]:.4f}"
                margin = "N/A" if team_data[9] is None else f"{team_data[9]:.4f}"
                auton = "N/A" if team_data[13] is None else f"{round((team_data[13]/8)*100, 2)}%"
                return f"Team Name: {team_data[0]}\n" \
                    f"GradeLevel: {team_data[1]}\n" \
                    f"MatchesPlayed: {team_data[2]}\n" \
                    f"W/L/T: {team_data[3]}/{team_data[4]}/{team_data[5]}\n" \
                    f"WinRate: {win_rate}\n" \
                    f"Average Margin Of Victory: {margin}\n" \
                    f"Skills High Score: {team_data[10]}\n" \
                    f"Driver High Score: {team_data[11]}\n" \
                    f"ProgrammingHighScore: {team_data[12]}\n" \
                    f"Average Autonomous Rounds Won Per Match: {auton}"

            else:
                return f"Team data not found."

        # Display team data in the textboxes
        gui.red1_textbox.configure(state="normal")
        gui.red1_textbox.delete("1.0", tkinter.END)
        if r1_data:
            formatted_data = format_team_data(r1_data)
            gui.red1_textbox.insert("0.0", formatted_data)
        else:
            gui.red1_textbox.insert("0.0", f"Team {r1_number} not found.")
        gui.red1_textbox.configure(state="disabled")

        gui.red2_textbox.configure(state="normal")
        gui.red2_textbox.delete("1.0", tkinter.END)
        if r2_data:
            formatted_data = format_team_data(r2_data)
            gui.red2_textbox.insert("0.0", formatted_data)
        else:
            gui.red2_textbox.insert("0.0", f"Team {r2_number} not found.")
        gui.red2_textbox.configure(state="disabled")

        gui.blue1_textbox.configure(state="normal")
        gui.blue1_textbox.delete("1.0", tkinter.END)
        if b1_data:
            formatted_data = format_team_data(b1_data)
            gui.blue1_textbox.insert("0.0", formatted_data)
        else:
            gui.blue1_textbox.insert("0.0", f"Team {b1_number} not found.")
        gui.blue1_textbox.configure(state="disabled")

        gui.blue2_textbox.configure(state="normal")
        gui.blue2_textbox.delete("1.0", tkinter.END)
        if b2_data:
            formatted_data = format_team_data(b2_data)
            gui.blue2_textbox.insert("0.0", formatted_data)
        else:
            gui.blue2_textbox.insert("0.0", f"Team {b2_number} not found.")
        gui.blue2_textbox.configure(state="disabled")

        gui.blue_team_score_textbox.configure(state="normal")
        gui.blue_team_score_textbox.delete("1.0", tkinter.END)
        gui.red_team_score_textbox.configure(state="normal")
        gui.red_team_score_textbox.delete("1.0", tkinter.END)

        # Calculate predicted winner based on team data (every team needs scores and autonomous stats)
        autonwinner = ""
        if all(data and data[7] is not None and data[8] is not None and data[13] is not None for data in (r1_data, r2_data, b1_data, b2_data)):
            


            red_scored = (r1_data[7] + r2_data[7])/2 
            blue_scored = (b1_data[7] + b2_data[7])/2
            red_scored_against = (r1_data[8] + r2_data[8])/2
            blue_scored_against = (b1_data[8] + b2_data[8])/2
            red_score = round((red_scored*1.5 + blue_scored_against*0.5)/2)
            blue_score = round((blue_scored*1.5 + red_scored_against*0.5)/2)

            red_auton = (r1_data[13] + r2_data[13])/2 
            blue_auton = (b1_data[13] + b2_data[13])/2            
            if red_auton > blue_auton:
                autonwinner = "Red is Predicted to Win the Autonomous Period"
                red_score = red_score + 8
            elif red_auton < blue_auton:
                autonwinner = "Blue is Predicted to Win the Autonomous Period"
                blue_score = blue_score + 8
            elif red_auton == blue_auton:
                autonwinner = "The Autonomous Period is Predicted to be a Tie"
                blue_score = blue_score + 4
                red_score = red_score + 4

            # Display the predicted scores in respective textboxes
            gui.red_team_score_textbox.configure(state="normal")
            gui.red_team_score_textbox.delete("1.0", tkinter.END)
            gui.red_team_score_textbox.insert("0.0", f"{round(red_score)}")

            gui.blue_team_score_textbox.configure(state="normal")
            gui.blue_team_score_textbox.delete("1.0", tkinter.END)
            gui.blue_team_score_textbox.insert("0.0", f"{round(blue_score)}")

            if red_score > blue_score:
                prediction = "Red Alliance is Predicted to Win the Match"
            elif blue_score > red_score:
                prediction = "Blue Alliance is Predicted to Win the Match"
            else:
                prediction = "It's predicted to be a Tie Match"
        else:
            prediction = "Incomplete team data for prediction."


        gui.blue_team_score_textbox.configure(state="disabled")
        gui.red_team_score_textbox.configure(state="disabled")



        # Display prediction in the prediction_textbox
        gui.prediction_textbox.configure(state="normal")
        gui.prediction_textbox.delete("1.0", tkinter.END)
        if autonwinner:
            gui.prediction_textbox.insert("0.0", f"{autonwinner}\n{prediction}")
        else:
            gui.prediction_textbox.insert("0.0", prediction)

        gui.prediction_textbox.configure(state="disabled")


# Create and run the app
app = App()
app.mainloop()

# Close the database connection
dbconnection.close()