--Data cleanup
DELETE FROM EventMatchResult where bluescore = redscore and bluescore = 0; --Matches not run
DELETE FROM EventMatchResult where resultsname like '%Practice%'; --Remove practice matches



--Fill matches played and total points scored
UPDATE Team
SET MatchesPlayed = sq.TotalMatchesPlayed, TotalScored = sq.TotalPointsScored
FROM (
	SELECT RedStats.TeamID, RedStats.RedScore + BlueStats.BlueScore AS TotalPointsScored, RedStats.RedMatches + BlueStats.BlueMatches AS TotalMatchesPlayed
	FROM
		(SELECT team.TeamID, SUM(emr.RedScore) As RedScore, COUNT(emr.EventMatchResultID) AS RedMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.RedTeam1ID OR team.TeamID = emr.RedTeam2ID)
		   WHERE emr.RedScore > 0 OR emr.BlueScore > 0
		GROUP BY team.TeamID) RedStats
	INNER JOIN
		(SELECT team.TeamID, SUM(emr.BlueScore) As BlueScore, COUNT(emr.EventMatchResultID) AS BlueMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.BlueTeam1ID OR team.TeamID = emr.BlueTeam2ID)
		   WHERE emr.RedScore > 0 OR emr.BlueScore > 0
		GROUP BY team.TeamID) BlueStats
	ON RedStats.TeamID = BlueStats.TeamID) sq

WHERE Team.TeamID = sq.TeamID;

--Fill total points scored against
UPDATE Team
SET TotalScoredAgainst = sq.TotalPointsScoredAgainst
FROM (
	SELECT RedStats.TeamID, RedStats.RedScore + BlueStats.BlueScore AS TotalPointsScoredAgainst, RedStats.RedMatches + BlueStats.BlueMatches AS TotalMatchesPlayed
	FROM
		(SELECT team.TeamID, SUM(emr.RedScore) As RedScore, COUNT(emr.EventMatchResultID) AS RedMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.BlueTeam1ID OR team.TeamID = emr.BlueTeam2ID)
		GROUP BY team.TeamID) RedStats
	INNER JOIN
		(SELECT team.TeamID, SUM(emr.BlueScore) As BlueScore, COUNT(emr.EventMatchResultID) AS BlueMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.RedTeam1ID OR team.TeamID = emr.RedTeam2ID)
		GROUP BY team.TeamID) BlueStats
	ON RedStats.TeamID = BlueStats.TeamID) sq

WHERE Team.TeamID = sq.TeamID;


--Update won matches
UPDATE Team
SET Wins = sq.WonMatches
FROM (
	SELECT RedStats.TeamID, RedStats.WonRedMatches + BlueStats.WonBlueMatches as WonMatches
	FROM
		(SELECT team.TeamID, COUNT(emr.EventMatchResultID) AS WonRedMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.RedTeam1ID OR team.TeamID = emr.RedTeam2ID)
		WHERE emr.RedScore > emr.BlueScore
		GROUP BY team.TeamID) RedStats
	INNER JOIN 
		(SELECT team.TeamID, COUNT(emr.EventMatchResultID) AS WonBlueMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.BlueTeam1ID OR team.TeamID = emr.BlueTeam2ID)
		WHERE emr.BlueScore > emr.RedScore
		GROUP BY team.TeamID) BlueStats 
	ON RedStats.TeamID = BlueStats.TeamID) sq
WHERE Team.TeamID = sq.TeamID;
	
--Update lost matches
UPDATE Team
SET Losses = sq.LostMatches
FROM (
	SELECT RedStats.TeamID, RedStats.LostRedMatches + BlueStats.LostBlueMatches as LostMatches
	FROM
		(SELECT team.TeamID, COUNT(emr.EventMatchResultID) AS LostRedMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.RedTeam1ID OR team.TeamID = emr.RedTeam2ID)
		WHERE emr.RedScore < emr.BlueScore
		GROUP BY team.TeamID) RedStats
	INNER JOIN 
		(SELECT team.TeamID, COUNT(emr.EventMatchResultID) AS LostBlueMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.BlueTeam1ID OR team.TeamID = emr.BlueTeam2ID)
		WHERE emr.BlueScore < emr.RedScore
		GROUP BY team.TeamID) BlueStats 
	ON RedStats.TeamID = BlueStats.TeamID) sq
WHERE Team.TeamID = sq.TeamID;
	
--Update lost matches
UPDATE Team
SET Ties = sq.TiedMatches
FROM (
	SELECT RedStats.TeamID, RedStats.TiedRedMatches + BlueStats.TiedBlueMatches as TiedMatches
	FROM
		(SELECT team.TeamID, COUNT(emr.EventMatchResultID) AS TiedRedMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.RedTeam1ID OR team.TeamID = emr.RedTeam2ID)
		WHERE (emr.RedScore = emr.BlueScore) and (emr.redscore > 0)
		GROUP BY team.TeamID) RedStats
	INNER JOIN 
		(SELECT team.TeamID, COUNT(emr.EventMatchResultID) AS TiedBlueMatches
		FROM team 
		   LEFT JOIN EventMatchResult emr ON (team.TeamID = emr.BlueTeam1ID OR team.TeamID = emr.BlueTeam2ID)
		WHERE (emr.BlueScore = emr.RedScore) and (emr.bluescore > 0)
		GROUP BY team.TeamID) BlueStats 
	ON RedStats.TeamID = BlueStats.TeamID) sq
WHERE Team.TeamID = sq.TeamID;

--Update winrate, scored averages
UPDATE Team
SET AverageScored = TotalScored/cast(MatchesPlayed as real),
  AverageScoredAgainst = TotalScoredAgainst/cast(MatchesPlayed as real),
  WinRate = wins/cast(MatchesPlayed as real),
  MarginOfVictory = (TotalScored - TotalScoredAgainst)/cast(MatchesPlayed as real);

--Update AP/WP Averages
UPDATE Team
SET AverageAPs = sq.AvgAPs, AverageWPs = AvgWPs, AverageAPsMatch = sq.AvgAPsMatch, AverageWPsMatch = sq. AvgWPsMatch, QualMatchCount = sq.QualMatches
FROM ( 
	SELECT etr.TeamID, SUM(QualStats.QualMatches) AS QualMatches, AVG(etr.APs) AS AvgAPs, AVG(etr.WPs) as AvgWPs, SUM(etr.APs)/CAST(SUM(QualStats.QualMatches) as REAL) AS AvgAPsMatch, SUM(etr.WPs)/CAST(SUM(QualStats.QualMatches) as REAL) AS AvgWPsMatch
	FROM
		(SELECT etr.EventID, etr.TeamID, COUNT(emr.EventMatchResultID) AS QualMatches
		FROM EventTeamResult etr 
			INNER JOIN EventMatchResult emr ON (etr.EventID = emr.EventID AND emr.ResultsName LIKE 'Qualifi%' AND (etr.TeamID = emr.RedTeam1ID OR etr.TeamID = emr.RedTeam2ID OR etr.TeamID = emr.BlueTeam1ID OR etr.TeamID = emr.BlueTeam2ID))
		GROUP BY etr.TeamID, etr.EventID) QualStats
			INNER JOIN EventTeamResult etr ON (etr.EventID = QualStats.EventID AND etr.TeamID = QualStats.TeamID)
	GROUP BY etr.TeamID) sq
WHERE Team.TeamID = sq.TeamID;  

--Update Qual Wins
UPDATE Team 
SET QualWins  = sq.TotalQualWins
FROM (
	SELECT BlueStats.TeamID, BlueStats.BlueQualWins, RedStats.RedQualWins, BlueStats.BlueQualWins + RedStats.RedQualWins AS TotalQualWins
	FROM (
			SELECT t.TeamID, COUNT(emr.EventMatchResultID) AS BlueQualWins
			FROM Team t
				LEFT JOIN EventMatchResult emr ON t.teamID = emr.BlueTeam1ID OR t.TeamID = emr.BlueTeam2ID
			WHERE emr.ResultsName LIKE 'Qualifi%' AND emr.BlueScore > emr.RedScore
			GROUP BY t.TeamID) BlueStats
		INNER JOIN 
		(
			SELECT t.TeamID, COUNT(emr.EventMatchResultID) AS RedQualWins
			FROM Team t
				LEFT JOIN EventMatchResult emr ON t.teamID = emr.RedTeam1ID OR t.TeamID = emr.RedTeam2ID
			WHERE emr.ResultsName LIKE 'Qualifi%' AND emr.BlueScore < emr.RedScore
			GROUP BY t.TeamID) RedStats ON RedStats.TeamID = BlueStats.TeamID) sq
WHERE Team.TeamID = sq.TeamID;

--Update AWPs
UPDATE Team
SET AverageAWPsMatch = ((AverageWPsMatch * QualMatchCount) - (QualWins * 2))/QualWins
--SELECT AverageWPsMatch, Team.QualMatchCount, (AverageWPsMatch * QualMatchCount) AS TotalWPs, ((AverageWPsMatch * QualMatchCount) - (Team.QualWins * 2)) AS AWPs, ((AverageWPsMatch * QualMatchCount) - (Team.QualWins * 2))/Team.QualWins AS AvgAWPs
