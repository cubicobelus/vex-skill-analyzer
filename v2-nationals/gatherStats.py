#pip install requests beautifulsoup4
from bs4 import BeautifulSoup

#pip install playwright
#playwright install (installs chromium + more)
from playwright.sync_api import sync_playwright, Playwright

from pathlib import Path

import re
import time, random
import sqlite3

global page
global dbcon, dbcur


def get_webpage(pageUrl, useReferer = 'https://www.robotevents.com/') :
    #add referer if not using clicks?
    page.goto(pageUrl, wait_until = 'domcontentloaded', referer = useReferer)
    
    #with sync_playwright() as p:
    #    browser = p.chromium.launch(headless = False)
    #    page = browser.new_page(user_agent = ua)
    #    page.goto(pageUrl)
    #    page.wait_for_timeout(2000)
    
    return page.content()


def process_eventpage(eventUrl) :
    eventCode = re.search('RE-VRC-2[34]-[0-9]+', eventUrl).group(0)
    eventID = getEventIDByCode(eventCode)
    if (eventID != 0) :
        print('Found event record, skipping', eventCode)
        return    
    
    htmlResponse = get_webpage(eventUrl)
    #htmlResponse = Path('eventpage.html').read_text(encoding='utf8')
    soup = BeautifulSoup(htmlResponse, 'html.parser')
    
    eventName = soup.h3.text.strip()
    #print('Name:', eventName)
    
    details = soup.find('div', class_='card-body')
    
    attributes = details.find_all('dt')
    values = details.find_all('dd')

    eventRegion = 'Unknown/virtual' #some Virtual skills events don't have a region specified
    for i in range(len(attributes)) :
        field = attributes[i].text.strip()
        if (field == 'Date') :
            eventDate = re.search('[0-9]+-[A-Za-z]+-[0-9]+', values[i].text).group(0)
        #    print('Date:', eventDate)
        #elif (field == 'Event Code') :
        #    eventCode = values[i].text
        #    print('Event Code:', eventCode)
        elif (field == 'Event Region') :
            eventRegion = values[i].text
        #    print('Event Region:', eventRegion)        
        elif (field == 'Event Type') :
            eventType = values[i].text
        #    print('Event Type:', eventType)
        #else :
        #    print(field, ': ',values[i].text)
    
    #Save Event information if doesn't exist
    #eventID = getEventIDByCode(eventCode)
    #if (eventID != 0) :
    #    print('Found event record, skipping', eventCode)
    #    return
    #else :
    eventID = addEvent(eventCode, eventRegion, eventDate, eventType, eventName)
    print('Added event record', eventCode)
    
    #return
    #Process results
    #page.locator("a:has-text(\"Results\")").click()
    page.get_by_role('link', name='Results', exact=True).click()
    
    time.sleep(2.75)
    #Path('resultpage-results.html').write_text(page.content(), encoding='utf8')
    
    soup = BeautifulSoup(page.content(), 'html.parser')
    
    Path('resultpage-results-' + eventCode + '.html').write_text(page.content(), encoding='utf8')
    
    cancelCheck = soup.find_all('div', class_='alert-danger')
    if len(cancelCheck) > 0 :
        if cancelCheck[0].text.strip() == '(Canceled)' :
            print('Cancel-check: Cancel found. Stopping processing', eventCode)
            return
        else :
            print('Cancel-check: alert-danger div found, text didnt match, continue.', eventCode)
    
    activeDivision = ''
    divisionDict = None
    divisions = soup.find('div', class_='col-md-10')
    sections = soup.find_all('section')
    
    #Find skill+division links, build a list
    if (divisionDict == None) :
        for section in sections :
            if (section.get('style') != 'display: none;') :
                subsections = section.find_all('div', class_='col-sm-12') 
                if len(subsections) > 0 :
                    divisions = subsections[0].find_all('a', class_='nav-link')
                    if len(divisions) > 0 and divisionDict == None:
                        divisionDict = {}
                        for division in divisions :
                            #print("adding>>", division.text)
                            divisionDict[division.text] = division
    #print('Divisions:', divisionDict)        
                    
    iterations = 0
    #process through the divisions
    while len(divisionDict) > 0 :
        iterations += 1
        if (iterations > 15) :
            print('iterations exceeded on result, remaining:', ','.join(divisionDict.keys()))
            break
            
        for section in sections :
            if (section.get('style') != 'display: none;') and (activeDivision == '') :
                #Find the active division
                subsections = section.find_all('div', class_='col-sm-12') 
                if len(subsections) > 0 :
                    divisions = subsections[0].find_all('a', class_='nav-link')
                    for division in divisions :
                        #print('checking>>>', division.parent.parent.parent)
                        if 'active' in division.get('class') :
                            activeDivision = division.text
                            #print('found active', activeDivision)
                            break
                            
            if (section.get('style') != 'display: none;') :
                if activeDivision in divisionDict : 
                    if (activeDivision == 'Skills') :
                        #print('HERE >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>', section.table.tbody.text)
                        if len(section.find_all('table')) == 0 :
                            print('Failure loading/parsing in skills, need to clear & retry.', eventCode)
                            return
                        resultRows = section.table.tbody.find_all('tr')
                        dataSet = []
                        for row in resultRows :
                            data = row.find_all('td')
                            if len(data) < 7 :
                                print('Error processing skills data', activeDivision, eventCode, 'event canceled, or skills not run?')
                                break
                            #Some events have a rank 0 team that's invalid, so skip
                            if int(data[0].text or 0) == 0 :
                                print('  Skills, skipping team rank #0', data[1].text)
                                continue
                            teamID = getTeamIDByNumber(data[1].text)
                            #print(data[0].text, data[1].text, data[2].text, data[3].text, data[4].text, data[5].text, data[6].text)
                            dataSet.append((eventID, teamID, int(data[0].text or 0), int(data[2].text or 0), int(data[3].text or 0), int(data[4].text or 0), int(data[5].text or 0), int(data[6].text or 0)))
                        insertSQL = 'INSERT INTO EventSkillsResult(EventID, TeamID, Rank, DriverAttempts, DriverHighScore, ProgrammerAttempts, ProgrammerHighScore, HighScoreTotal) VALUES(?, ?, ?, ?, ?, ?, ?, ?);'
                        if len(dataSet) > 0 :
                            res = dbcur.executemany(insertSQL, dataSet)
                            dbcon.commit()
                        
                        divisionDict.pop(activeDivision) #remove from dictionary, avoid duplicate processing
                    else : #should be a routine tournament style match, division title varies from numbers to words
                        #Special check to see if a division is sub-divided, many are duplicated, many are accidental and only have data in one. Need to custom handle
                        subDiv = section.find('div', class_='col-xxl-8')
                        subLinks = subDiv.find_all('a', class_='nav-link')
                        if len(subLinks) > 1 :
                            print('  Warning: Found multiple sub-links in division', activeDivision, len(subLinks), '--', eventCode)
                            
                        resultRows = section.find_all('tr', class_='match-result')
                        dataSet = []
                        for row in resultRows :
                            data = row.find_all('td')
                            if len(data) < 9 :
                                print('Error processing', activeDivision, eventCode, 'not enough columns.')
                                return
                            redTeam1ID = getTeamIDByNumber(data[1].text)
                            redTeam2ID = getTeamIDByNumber(data[2].text)
                            blueTeam1ID = getTeamIDByNumber(data[5].text)
                            blueTeam2ID = getTeamIDByNumber(data[6].text)
                            #print((eventID, data[0].text, activeDivision, redTeam1ID, redTeam2ID, blueTeam1ID, blueTeam2ID, int(data[4].text or 0), int(data[8].text or 0)))
                            dataSet.append((eventID, data[0].text, activeDivision, redTeam1ID, redTeam2ID, blueTeam1ID, blueTeam2ID, int(data[4].text or 0), int(data[8].text or 0)))
                        insertSQL = 'INSERT INTO EventMatchResult(EventID, ResultsName, Division, RedTeam1ID, RedTeam2ID, BlueTeam1ID, BlueTeam2ID, RedScore, BlueScore) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?);'
                        res = dbcur.executemany(insertSQL, dataSet)
                        dbcon.commit()
                        
                        #print('W/L stats...')
                        subsection = section.find_all('div', class_='col-xxl-4')[0]
                        if len(subsection.find_all('tbody')) == 0 :
                            print('No W/L stats or canceled', eventCode, activeDivision)
                            divisionDict.pop(activeDivision) #remove from dictionary, avoid duplicate processing
                            continue
                        resultRows = subsection.tbody.find_all('tr')
                        dataSet = []
                        for row in resultRows :
                            data = row.find_all('td')
                            if len(data) < 5 :
                                print('  Invalid W/L stat table, skipping', eventCode, 'division:', activeDivision)
                                break
                            teamID = getTeamIDByNumber(data[1].text)
                            #print(data[0].text, data[1].text, data[4].text)
                            vals = data[4].text.split(' / ')
                            
                            dataSet.append((eventID, teamID, activeDivision, data[0].text, int(vals[0] or 0), int(vals[1] or 0), int(vals[2] or 0)))
                        insertSQL = 'INSERT INTO EventTeamResult(EventID, TeamID, Division, Rank, WPs, APs, SPs) VALUES(?, ?, ?, ?, ?, ?, ?);'
                        #print(dataSet)
                        res = dbcur.executemany(insertSQL, dataSet)
                        dbcon.commit()

                        divisionDict.pop(activeDivision) #remove from dictionary, avoid duplicate processing
        
        if len(divisionDict) > 0 :
            nextDivision = divisionDict.popitem() #get next up
            divisionDict[nextDivision[0]] = nextDivision[1] #add it back in
            #print('need to perform a click, and reprocess for:', nextDivision[0], nextDivision[1])
            #print("a:has-href(\"" + nextDivision[1].get('href') + "\")")
            #print("a:has-text(\"" + nextDivision[0] + "\")")
            #page.locator("a:has-text(\"" + nextDivision[0] + "\")").click()
            page.get_by_role('link', name=nextDivision[0], exact=True).first.click() #added first for some events having the same division duplicated
            
            time.sleep(2.75)
            #Path('resultpage-results-division.html').write_text(page.content(), encoding='utf8')
            Path('resultpage-results-click-' + eventCode + '.html').write_text(page.content(), encoding='utf8')
            htmlResponse = page.content()
            soup = BeautifulSoup(htmlResponse, 'html.parser')
            activeDivision = ''
            sections = soup.find_all('section')
            
    #time.sleep(random.randint(1,3)) #wait after processing one
    time.sleep(3)

    
def process_tmp() :
    eventID = 1
    
    eventUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2287.html#results-'
    htmlResponse = get_webpage(eventUrl)
    #htmlResponse = Path('eventpage.html').read_text(encoding='utf8')
    soup = BeautifulSoup(htmlResponse, 'html.parser')
    
    cancelCheck = soup.find_all('div', class_='alert-danger')
    if len(cancelCheck) > 0 :
        if cancelCheck[0].text.strip() == '(Canceled)' :
            print('cancel found!')
        else :
            print('div found, no cancel')
    else :
        print('no div found, good match?')
    
    return
    
    #Path('resultpage-results-division.html').write_text(page.content(), encoding='utf8')
    

    
def process_teams() :
    res = dbcur.execute("SELECT TeamID, TeamNumber FROM Team WHERE (TeamName IS NULL) OR (TeamName = '');")
    response = res.fetchall()
    for team in response :
        #print('https://www.robotevents.com/teams/V5RC/' + team[1])
        #continue
        #htmlResponse = Path('teampage.html').read_text(encoding='utf8')
        htmlResponse = get_webpage('https://www.robotevents.com/teams/V5RC/' + team[1], 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3690.html#teams')
        soup = BeautifulSoup(htmlResponse, 'html.parser')
        print('Updating team', team[1])
        details = soup.find('table', id='info')
        attributes = details.find_all('th')
        values = details.find_all('td')
        teamName = ''
        teamField = ''
        teamRegion = ''
        robotName = ''
        for i in range(len(attributes)) :
            field = attributes[i].text.strip()
            if (field == 'Team Name:') :
                teamName = values[i].text
                #print('Team Name:', teamName)
            elif (field == 'Grade Level:') :
                teamField = values[i].text
                #print('Grade Level:', teamField)
            elif (field == 'Location:') :
                teamRegion = ' '.join(values[i].text.split())
                #print('Location:', teamRegion)
            elif (field == 'Robot Name:') :
                robotName = values[i].text
                #print('Robot:', robotName)
        
        updateSQL = 'UPDATE Team SET TeamName = ?, TeamLocation = ?, RobotName = ?, GradeLevel = ? WHERE TeamID = ?;'
        res = dbcur.execute(updateSQL, (teamName, teamRegion, robotName, teamField, team[0]))
        dbcon.commit()
        #time.sleep(random.randint(1,3))
        time.sleep(3)
    
def process_eventlist(pageUrl, pageNum = 1, pageMax = 0) :
    processed = 0
    if (pageNum == 1) :
        htmlResponse = get_webpage(pageUrl)
        #htmlResponse = Path('resultpage.html').read_text(encoding='utf8')
        #class = "page-item" with highest #, if none, process this page only
    else :
        #htmlResponse = Path('resultpage.html').read_text(encoding='utf8')
        htmlResponse = get_webpage(pageUrl + '&page=' + str(pageNum), pageUrl)
        
    soup = BeautifulSoup(htmlResponse, 'html.parser')
    print('  processing page', pageNum)
    if (pageMax == 0) :
        page_nums = soup.find_all(class_='page-link')
            
        if (len(page_nums) > 1) :
            pageMax = page_nums[-2].text
        else :
            pageMax = 1
        pageMax = int(pageMax)
        print('max pages: ', pageMax)
    
    events = soup.find_all(href=re.compile('RE-VRC-2[34]-.+.html'))
    for link in events :
        #print(link.get('href'))
        process_eventpage(link.get('href'))
        processed += 1
        if (processed % 8) == 0 :
            print('Sleeping 5 seconds. Processed', processed)
            time.sleep(5) #5 second pause after 8 records
        
    
    if pageNum < pageMax :
        pageNum += 1
        process_eventlist(pageUrl, pageNum, pageMax)
    
    #nextpage = soup.find('a', {'class': 'page-link', 'rel': True})
    #print(nextpage.get('rel')[0])
    #if (len(nextpage) > 0 and nextpage.get('rel')[0] == 'next') :
    #    print('found a next page')


def getTeamIDByNumber(TeamNumber) :
    res = dbcur.execute('SELECT TeamID FROM Team WHERE TeamNumber = ?;', (TeamNumber,))
    response = res.fetchall()
    if (len(response) > 0) :
        return response[0][0]
    else :
        res = dbcur.execute('INSERT INTO Team(TeamNumber) VALUES(?);', (TeamNumber,))
        dbcon.commit()
        res = dbcur.execute('SELECT TeamID FROM Team WHERE TeamNumber = ?;', (TeamNumber,))
        response = res.fetchall()
        return response[0][0]

def getEventIDByCode(ecode) :
    res = dbcur.execute('SELECT EventID FROM Event WHERE EventCode = ?;', (ecode,))
    response = res.fetchall()
    if (len(response) > 0) :
        return response[0][0]
    else :
        return 0
    
def addEvent(ecode, eregion, edate, etype, ename) :
    res = dbcur.execute('INSERT INTO Event(EventCode, EventRegion, EventDate, EventType, EventName) VALUES(?, ?, ?, ?, ?);', (ecode, eregion, edate, etype, ename))
    dbcon.commit()
    res = dbcur.execute('SELECT EventID FROM Event WHERE EventCode = ?;', (ecode,))
    response = res.fetchall()
    return response[0][0] 

#All high school  events
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&seasonId=181&eventType=&name=&grade_level_id=3&level_class_id=&from_date=&to_date=&event_region=&city=&distance=30'
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition'

#Ohio - 3 pages
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&country_region_id=47&seasonId=181&eventType=&name=&grade_level_id=3&level_class_id=&from_date=&to_date=&event_region=&city=&distance=30'

#Oklahoma - 1 page
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&country_region_id=48&seasonId=181&eventType=&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance=30'
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&country_region_id=48&seasonId=181&eventType=&name=&grade_level_id=3&level_class_id=&from_date=2023-10-01&to_date=2023-10-31&event_region=&city=&distance=30'

#Florida - 2 pages
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&country_region_id=18&seasonId=181&eventType=&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance=30'

#China - 3 pages
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=49&seasonId=&eventType=1&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance=30'

#Canada
#startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=39&seasonId=&eventType=1&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance='

#California
startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&country_region_id=12&seasonId=&eventType=1&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance='

#usa
startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=244&seasonId=181&eventType=1&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance='

#ALL tournaments
startUrl = 'https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=*&seasonId=181&eventType=1&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance='

with sync_playwright() as pwright : 
    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    )
    
    dbcon = sqlite3.connect('VRCv5OUstats.db')
    dbcur = dbcon.cursor()
    
    #res = dbcur.execute('SELECT * FROM Team')
    #print(getTeamIDByNumber('74074X'))
    
    #process_tmp()
    #dbcon.close()
    #exit()
    
    browser = pwright.chromium.launch(headless = False)
    page = browser.new_page(user_agent = ua)
    
    #process_tmp()
    #dbcon.close()
    #exit()
    
    #process_eventlist(startUrl)
    #process_eventlist('https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=71&seasonId=&eventType=1&name=&grade_level_id=&level_class_id=&from_date=2024-02-01&to_date=2024-02-29&event_region=&city=&distance=30')
    #process_eventpage('https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2559.html')
    process_teams()
    #process_eventpage('https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5114.html')
    #process_eventlist('https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=*&seasonId=181&eventType=9&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance=')
    #process_eventlist('https://www.robotevents.com/robot-competitions/vex-robotics-competition?country_id=*&seasonId=181&eventType=2&name=&grade_level_id=&level_class_id=&from_date=&to_date=&event_region=&city=&distance=')
    #redolist = {'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3203.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4929.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3121.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3120.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3665.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3664.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3447.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4493.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4494.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5095.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5224.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3399.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4308.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2543.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1657.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2891.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4654.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3949.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3418.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3482.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3853.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3954.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4361.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3284.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4459.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4069.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1739.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1956.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3173.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3981.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2961.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2456.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2024.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2421.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2075.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2073.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3612.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2466.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2031.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2628.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2898.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1630.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2858.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2380.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2532.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3358.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3926.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4378.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4290.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1936.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2910.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4927.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3274.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4120.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2429.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2704.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3710.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3767.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3408.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2527.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5164.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4524.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4381.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4789.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3514.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4384.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4615.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1568.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2621.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3787.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4525.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2112.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5049.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5160.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4382.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5200.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4501.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4996.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4772.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3108.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1616.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4363.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4213.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5110.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4214.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2162.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4228.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4770.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1818.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1785.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1910.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1825.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1786.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1900.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2009.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1962.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1787.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1908.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2274.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1788.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1927.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2609.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2307.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2391.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3354.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4259.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4602.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2309.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3355.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3821.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4368.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4275.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3444.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-3277.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4938.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4933.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4914.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5197.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5183.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4940.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4818.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4697.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-1502.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4819.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-4520.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-2934.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5101.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-23-5099.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5262.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5294.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5299.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5361.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5240.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5290.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5344.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5367.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5309.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5352.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5279.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5348.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5453.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5458.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5432.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5470.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5454.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5459.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5455.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5460.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5456.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5461.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5485.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5330.html', 'https://www.robotevents.com/robot-competitions/vex-robotics-competition/RE-VRC-24-5539.html'}
    #for event in redolist :
    #    process_eventpage(event)
    #process_teams()
    browser.close()
    dbcon.close()


