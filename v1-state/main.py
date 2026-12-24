import pandas as pd

# Read the CSV file
df = pd.read_csv('AllTournaments.csv')

# Dictionary to store team statistics
team_stats = {}

# Iterate over each row in the dataframe
for index, row in df.iterrows():
    # Update statistics for red team 1
    team = row['Red Team 1']
    if team not in team_stats:
        team_stats[team] = {'wins': 0, 'losses': 0, 'ties': 0, 'games': 0, 'total_scored': 0, 'total_scored_against': 0, 'sos': 0, 'mov': []}
    team_stats[team]['games'] += 1
    team_stats[team]['total_scored'] += row['Red Score']
    team_stats[team]['total_scored_against'] += row['Blue Score']
    if row['Winner'] == 'Red':
        team_stats[team]['wins'] += 1
    elif row['Winner'] == 'Blue':
        team_stats[team]['losses'] += 1
    else:
        team_stats[team]['ties'] += 1

    # Update statistics for red team 2
    team = row['Red Team 2']
    if team not in team_stats:
        team_stats[team] = {'wins': 0, 'losses': 0, 'ties': 0, 'games': 0, 'total_scored': 0, 'total_scored_against': 0, 'sos': 0, 'mov': []}
    team_stats[team]['games'] += 1
    team_stats[team]['total_scored'] += row['Red Score']
    team_stats[team]['total_scored_against'] += row['Blue Score']
    if row['Winner'] == 'Red':
        team_stats[team]['wins'] += 1
    elif row['Winner'] == 'Blue':
        team_stats[team]['losses'] += 1
    else:
        team_stats[team]['ties'] += 1

    # Update statistics for blue team 1
    team = row['Blue Team 1']
    if team not in team_stats:
        team_stats[team] = {'wins': 0, 'losses': 0, 'ties': 0, 'games': 0, 'total_scored': 0, 'total_scored_against': 0, 'sos': 0, 'mov': []}
    team_stats[team]['games'] += 1
    team_stats[team]['total_scored'] += row['Blue Score']
    team_stats[team]['total_scored_against'] += row['Red Score']
    if row['Winner'] == 'Blue':
        team_stats[team]['wins'] += 1
    elif row['Winner'] == 'Red':
        team_stats[team]['losses'] += 1
    else:
        team_stats[team]['ties'] += 1

    # Update statistics for blue team 2
    team = row['Blue Team 2']
    if team not in team_stats:
        team_stats[team] = {'wins': 0, 'losses': 0, 'ties': 0, 'games': 0, 'total_scored': 0, 'total_scored_against': 0, 'sos': 0, 'mov': []}
    team_stats[team]['games'] += 1
    team_stats[team]['total_scored'] += row['Blue Score']
    team_stats[team]['total_scored_against'] += row['Red Score']
    if row['Winner'] == 'Blue':
        team_stats[team]['wins'] += 1
    elif row['Winner'] == 'Red':
        team_stats[team]['losses'] += 1
    else:
        team_stats[team]['ties'] += 1

# Calculate Strength of Schedule (SoS)
for team, stats in team_stats.items():
    # Opponents are the other alliance: blue teams when this team was red, red teams when it was blue
    opponents = [row['Blue Team 1'] for index, row in df.iterrows() if team in (row['Red Team 1'], row['Red Team 2'])] + \
                [row['Blue Team 2'] for index, row in df.iterrows() if team in (row['Red Team 1'], row['Red Team 2'])] + \
                [row['Red Team 1'] for index, row in df.iterrows() if team in (row['Blue Team 1'], row['Blue Team 2'])] + \
                [row['Red Team 2'] for index, row in df.iterrows() if team in (row['Blue Team 1'], row['Blue Team 2'])]
    opponent_wins = sum(team_stats[opponent]['wins'] for opponent in opponents if opponent in team_stats)
    opponent_games = sum(team_stats[opponent]['games'] for opponent in opponents if opponent in team_stats)
    team_stats[team]['sos'] = opponent_wins / opponent_games if opponent_games > 0 else 0

# Calculate Margin of Victory (MoV)
for team, stats in team_stats.items():
    # Margin from this team's side: red score minus blue when it was red, blue minus red when it was blue
    mov = [(row['Red Score'] - row['Blue Score']) if team in [row['Red Team 1'], row['Red Team 2']] else (row['Blue Score'] - row['Red Score'])
           for index, row in df.iterrows() if team in [row['Red Team 1'], row['Red Team 2'], row['Blue Team 1'], row['Blue Team 2']]]
    team_stats[team]['mov'] = mov



# Calculate and display win rates, average scores, SoS, MoV, and final ranking
for team, stats in team_stats.items():
    win_rate = stats['wins'] / stats['games'] if stats['games'] > 0 else 0
    avg_scored = stats['total_scored'] / stats['games'] if stats['games'] > 0 else 0
    avg_scored_against = stats['total_scored_against'] / stats['games'] if stats['games'] > 0 else 0
    sos = stats['sos']
    mov = sum(stats['mov']) / len(stats['mov']) if len(stats['mov']) > 0 else 0
    # Calculate final ranking
    ranking = ( 20 + (win_rate * 0.25 + avg_scored * 0.25 - avg_scored_against * 0.25 + sos * 0.15 + mov * 0.1)) #/ 0.75
    stats['ranking'] = ranking
    stats['avg_scored'] = avg_scored
    stats['avg_scored_against'] = avg_scored_against

# Display the oklahoma ranking
def display_oklahoma_ranking():
    print("Oklahoma Rankings:")
    for rank, (team, stats) in enumerate(sorted(team_stats.items(), key=lambda x: x[1]['ranking'], reverse=True), start=1):
        print(f'{rank}. {team}: Ranking: {stats["ranking"]:.1f}')
    print('')

# Function to display a specific statistic leaderboard
def display_statistic_leaderboard(statistic):
    #print(statistic)
    statistic = statistic.lower()  # Convert input to lowercase
    if statistic == 'ranking':
        display_oklahoma_ranking()
    elif statistic == 'win_rate':
        total_games = sum(stats['games'] for stats in team_stats.values())
        if total_games == 0:
            print('No games have been played yet.')
            print('')
            return
        for team, stats in team_stats.items():
            stats['win_rate'] = stats['wins'] / stats['games'] if stats['games'] > 0 else 0
        statistic = 'win_rate'
    elif statistic in ('total_scored', 'average_scored'):
        for team, stats in team_stats.items():
            stats['avg_scored'] = stats['total_scored'] / stats['games'] if stats['games'] > 0 else 0
        statistic = 'avg_scored'
    elif statistic in ('total_scored_against', 'average_scored_against'):
        for team, stats in team_stats.items():
            stats['avg_scored_against'] = stats['total_scored_against'] / stats['games'] if stats['games'] > 0 else 0
        statistic = 'avg_scored_against'
    else: #statistic not in ['sos', 'mov']:
        print('Invalid statistic choice. Please try again.')
        print('')
        return
    
    sorted_teams = sorted(team_stats.items(), key=lambda x: x[1][statistic], reverse=True)
    for rank, (team, stats) in enumerate(sorted_teams, start=1):
        if statistic == 'win_rate':
            print(f'{rank}. {team}: {statistic.replace("_", " ").capitalize()}: {stats[statistic] * 100 :.2f}%')
        else:
            print(f'{rank}. {team}: {statistic.replace("_", " ").capitalize()}: {stats[statistic]:.2f}')
    print('')





# Function to display all stats for a specific team
def display_team_stats(team):
    team = team.upper()  # Convert input to uppercase
    if team in team_stats:
        stats = team_stats[team]
        print(f'Team: {team}')
        print(f'Overall Record: {stats["wins"]}-{stats["losses"]}-{stats["ties"]}')
        print(f'Win Rate: {stats["wins"] / stats["games"] * 100:.2f}%')
        print(f'Average Scored: {stats["avg_scored"]:.2f}')
        print(f'Average Scored Against: {stats["avg_scored_against"]:.2f}')
        print(f'Strength of Schedule: {stats["sos"] * 100:.2f}%')
        print(f'Margin of Victory: {sum(stats["mov"]) / len(stats["mov"]):.2f}')
        print(f'Ranking: {stats["ranking"]:.1f}')
        print('')
    else:
        print(f'Team "{team}" not found in the statistics.')
        print('')


display_oklahoma_ranking()

# Ask the user which statistic leaderboard they want to see
while True:
    choice = input('Do you want to see a specific leaderboard (type "leaderboard") or look up a team (type "team")? ')
    if choice.lower() == 'leaderboard':
        statistic_choice = input('Which statistic leaderboard do you want to see (ranking, win rate, average scored, average scored against)? ') #, strength of schedule, margin of victory)? ')
        display_statistic_leaderboard(statistic_choice.lower().replace(' ', '_'))
    elif choice.lower() == 'team':
        team_choice = input('Enter the team name: ')
        display_team_stats(team_choice)
    else:
        print('Invalid choice. Please try again.')
        print('')
